"""Recompute thesis results and build publication figures from auditable CSV data."""

import csv
import hashlib
import json
import math
import platform
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import scipy
from scipy import stats


ROOT = Path(__file__).resolve().parents[1]
GROUPS = ['CK', 'B1', 'B2']
COLOURS = {'CK':'#697571', 'B1':'#0072B2', 'B2':'#D55E00'}
MARKERS = {'CK':'o', 'B1':'s', 'B2':'^'}
ENDPOINTS = [
    ('fresh_weight','root','根鲜重','Root fresh weight','g'),
    ('fresh_weight','shoot','地上部鲜重','Shoot fresh weight','g'),
    ('cd_concentration','root','根镉浓度','Root Cd concentration','µg/g DW'),
    ('cd_concentration','shoot','地上部镉浓度','Shoot Cd concentration','µg/g DW'),
    ('mda','shoot','MDA','MDA','µmol/g FW'),
    ('h2o2','shoot','过氧化氢','Hydrogen peroxide','µmol/g FW'),
    ('superoxide','shoot','超氧阴离子','Superoxide proxy','workbook µmol/g FW'),
    ('b_concentration','root','根硼浓度','Root B concentration','mg/kg DW'),
    ('b_concentration','shoot','地上部硼浓度','Shoot B concentration','mg/kg DW'),
]


def write_csv(path, rows):
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def summarize(values):
    array = np.asarray(values,dtype=float)
    n = len(array)
    mean = float(array.mean())
    sd = float(array.std(ddof=1))
    radius = float(stats.t.ppf(0.975,n-1)*sd/math.sqrt(n))
    return {'n':n,'mean':mean,'sd':sd,'ci_low':mean-radius,'ci_high':mean+radius}


def main():
    observations_path = ROOT/'data/observations.csv'
    with observations_path.open(encoding='utf-8-sig',newline='') as stream:
        records = list(csv.DictReader(stream))
    for record in records:
        record['value'] = float(record['value'])
    index = defaultdict(list)
    for record in records:
        index[(record['metric'],record['tissue'],record['group'])].append(record)
    summary_rows = []
    for key, items in index.items():
        summary_rows.append({'metric':key[0],'tissue':key[1],'group':key[2],'unit':items[0]['unit'],**summarize([r['value'] for r in items])})
    summaries = {(r['metric'],r['tissue'],r['group']):r for r in summary_rows}
    effects = []
    for metric,tissue,label,english,unit in ENDPOINTS:
        control = summaries[(metric,tissue,'CK')]
        for group in ['B1','B2']:
            treated = summaries[(metric,tissue,group)]
            a = treated['sd']**2/treated['n']
            b = control['sd']**2/control['n']
            se = math.sqrt(a+b)
            df = (a+b)**2/(a*a/(treated['n']-1)+b*b/(control['n']-1))
            difference = treated['mean']-control['mean']
            radius = float(stats.t.ppf(0.975,df)*se)
            p = float(2*stats.t.sf(abs(difference/se),df))
            effects.append({'metric':metric,'tissue':tissue,'label':label,'group':group,'unit':unit,'n_control':control['n'],'n_treatment':treated['n'],'control_mean':control['mean'],'treatment_mean':treated['mean'],'difference':difference,'ci_low':difference-radius,'ci_high':difference+radius,'percent_change':100*difference/control['mean'],'welch_df':df,'p_raw':p})
    running = 0.0
    for rank,item in enumerate(sorted(effects,key=lambda r:r['p_raw'])):
        running = max(running,min(1.0,item['p_raw']*(len(effects)-rank)))
        item['p_holm'] = running

    fractions = []
    for tissue in ['root','shoot']:
        for group in GROUPS:
            components = {}
            for metric in ['fraction_wall','fraction_organelle','fraction_soluble']:
                components[metric] = {r['record_id']:r for r in index[(metric,tissue,group)]}
            assert all(set(items)==set(components['fraction_wall']) for items in components.values())
            for record_id in components['fraction_wall']:
                total = sum(items[record_id]['value'] for items in components.values())
                for metric,items in components.items():
                    raw = items[record_id]
                    fractions.append({'metric':metric+'_share','tissue':tissue,'group':group,'record_id':record_id,'value':100*raw['value']/total,'unit':'% recovered fractions','source_sheet':raw['source_sheet'],'source_cell':raw['source_cell'],'denominator':total,'derivation':'100 × component / (F1 + F2 + F3), computed within each record'})
    fraction_index = defaultdict(list)
    for record in fractions:
        fraction_index[(record['metric'],record['tissue'],record['group'])].append(record)
    fraction_summary = []
    for key,items in fraction_index.items():
        fraction_summary.append({'metric':key[0],'tissue':key[1],'group':key[2],**summarize([r['value'] for r in items])})

    output = ROOT/'results'
    figures = ROOT/'docs/figures'
    for folder in [output,figures,ROOT/'docs/data']:
        folder.mkdir(parents=True,exist_ok=True)
    write_csv(output/'summary.csv',summary_rows)
    write_csv(output/'contrasts.csv',effects)
    write_csv(output/'fraction_shares.csv',fractions)

    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':7,'axes.labelsize':7,'axes.titlesize':8,'xtick.labelsize':7,'ytick.labelsize':6.5,'axes.linewidth':0.65,'lines.linewidth':0.9,'pdf.fonttype':42,'ps.fonttype':42,'savefig.dpi':450})
    figure_checks = []

    def panel(ax,metric,tissue,title,unit,letter,source_index=index,confidence=True):
        highs=[]
        for x,group in enumerate(GROUPS):
            items=source_index[(metric,tissue,group)]
            values=np.array([r['value'] for r in items])
            info=summarize(values)
            offsets=np.linspace(-0.14,0.14,len(values))
            ax.scatter(x+offsets,values,s=12,c=COLOURS[group],marker=MARKERS[group],alpha=0.72,linewidths=0.25,edgecolors='white',zorder=3)
            half=(info['ci_high']-info['mean']) if confidence else info['sd']
            ax.errorbar(x+0.24,info['mean'],yerr=half,fmt='_',markersize=7,color=COLOURS[group],capsize=2,elinewidth=0.9,zorder=4)
            highs.extend([float(values.max()),info['mean']+half])
            ax.text(x,-0.15,f"n={len(values)}",transform=ax.get_xaxis_transform(),ha='center',fontsize=6,color='#55625E')
        ax.set_xticks(range(3),GROUPS)
        ax.set_xlim(-0.45,2.6)
        ax.set_ylim(0,max(highs)*1.13)
        ax.set_ylabel(unit)
        ax.set_title(title,loc='left',pad=8)
        ax.text(-0.18,1.10,letter,transform=ax.transAxes,fontweight='bold',fontsize=9)
        ax.spines[['top','right']].set_visible(False)
        ax.tick_params(width=0.65,length=2.5)
        ax.yaxis.set_major_locator(plt.MaxNLocator(4,prune='upper'))

    def save(fig,name,caption):
        fig.savefig(figures/(name+'.png'),facecolor='white')
        fig.savefig(figures/(name+'.pdf'),facecolor='white')
        fig.canvas.draw()
        renderer=fig.canvas.get_renderer()
        outside=[]
        for text in fig.findobj(matplotlib.text.Text):
            if text.get_visible() and text.get_text().strip():
                extent=text.get_window_extent(renderer)
                if extent.x0 < -1 or extent.y0 < -1 or extent.x1>fig.bbox.width+1 or extent.y1>fig.bbox.height+1:
                    outside.append(text.get_text())
        figure_checks.append({'figure':name,'width_mm':round(fig.get_figwidth()*25.4,3),'height_mm':round(fig.get_figheight()*25.4,3),'text_outside_canvas':outside,'caption':caption})
        plt.close(fig)

    fig,axes=plt.subplots(2,2,figsize=(183/25.4,148/25.4))
    fig.subplots_adjust(left=0.105,right=0.97,bottom=0.14,top=0.92,wspace=0.40,hspace=0.67)
    for ax,args in zip(axes.flat,[("fresh_weight","root","Root fresh weight","g","a"),("fresh_weight","shoot","Shoot fresh weight","g","b"),("cd_concentration","root","Root Cd concentration","µg/g DW","c"),("cd_concentration","shoot","Shoot Cd concentration","µg/g DW","d")]):
        panel(ax,*args)
    save(fig,'fig1-growth-cadmium','Points represent available pot observations. Offset crossbars show means and two-sided 95% t confidence intervals. Fresh weight n=6 per group, Cd concentration n=4. Root and shoot Cd axes use different ranges; compare values within panels.')

    fig,axes=plt.subplots(1,3,figsize=(183/25.4,78/25.4))
    fig.subplots_adjust(left=0.09,right=0.98,bottom=0.24,top=0.82,wspace=0.60)
    for ax,args in zip(axes,[("mda","shoot","Lipid peroxidation","µmol/g FW","a"),("h2o2","shoot","Hydrogen peroxide","µmol/g FW","b"),("superoxide","shoot","Superoxide proxy*","workbook µmol/g FW","c")]):
        panel(ax,*args)
    save(fig,'fig2-oxidative-stress','All 6 recorded observations per group are retained. Crossbars show mean and 95% t CI. Superoxide units follow the workbook and require reconciliation with the thesis prose, which uses U/g FW.')

    fig,axes=plt.subplots(2,2,figsize=(183/25.4,148/25.4))
    fig.subplots_adjust(left=0.10,right=0.97,bottom=0.14,top=0.92,wspace=0.38,hspace=0.67)
    for ax,args in zip(axes.flat,[("fraction_wall_share","root","Root cell wall","% of recovered Cd","a"),("fraction_wall_share","shoot","Shoot cell wall","% of recovered Cd","b"),("fraction_organelle_share","root","Root organelles","% of recovered Cd","c"),("fraction_organelle_share","shoot","Shoot organelles","% of recovered Cd","d")]):
        panel(ax,*args,source_index=fraction_index,confidence=False)
    for ax in axes[0]: ax.set_ylim(0,100)
    for ax in axes[1]: ax.set_ylim(0,10)
    save(fig,'fig3-fraction-shares','Proportions use each record’s F1+F2+F3 sum. Points are available records; crossbars show mean ± SD. Root n=3, shoot n=4 per group. Unit and recovery metadata need confirmation before interpreting absolute amounts or a mass balance.')

    fig,axes=plt.subplots(1,2,figsize=(183/25.4,85/25.4))
    fig.subplots_adjust(left=0.10,right=0.97,bottom=0.24,top=0.84,wspace=0.38)
    panel(axes[0],'b_concentration','root','Root B concentration','mg/kg DW','a')
    panel(axes[1],'b_concentration','shoot','Shoot B concentration','mg/kg DW','b')
    save(fig,'fig4-boron','Available pot observations and mean with 95% t CI. n=4 per treatment and tissue. This figure documents the measured B exposure response.')

    effect_lookup={(r['metric'],r['tissue'],r['group']):r for r in effects}
    h_control=[r['value'] for r in index[('h2o2','shoot','CK')]]
    h_high=[r['value'] for r in index[('h2o2','shoot','B2')]]
    sensitivity={
        'all_primary_records':{'n_control':6,'n_b2':6,'control_mean':float(np.mean(h_control)),'b2_mean':float(np.mean(h_high)),'percent_change':100*(float(np.mean(h_high))/float(np.mean(h_control))-1)},
        'workbook_display_subset':{'n_control':5,'n_b2':5,'control_mean':float(np.mean([v for i,v in enumerate(h_control) if i!=4])),'b2_mean':float(np.mean(h_high[:5])),'excluded_record_ids':['CK-5','B2-6']},
    }
    subset=sensitivity['workbook_display_subset']
    subset['percent_change']=100*(subset['b2_mean']/subset['control_mean']-1)
    audits=[
        {'id':'A1','severity':'已修复','title':'重复数依据逐指标记录','evidence':'用户确认每处理 6 盆。鲜重与 ROS/MDA 各 6 条，元素含量 4 条，根亚细胞组分 3 条、地上部 4 条。','action':'按实际可用样本展示 n，说明测量子集的选择过程尚未提供。'},
        {'id':'A2','severity':'已拦截','title':'均值补齐导致伪重复风险','evidence':'Sheet1!E5 为 AVERAGE(E2:E4)，E6:E7 继续重复均值，其他元素列也存在类似补齐。','action':'从原始指标工作表提取记录，汇总表不作为额外样本；逐指标统计，保留 source_cell。'},
        {'id':'A3','severity':'已修复','title':'分配比例的分母引用错误','evidence':'Sheet1!J2 = I:I/N:N，其中 N 为 H2O2；缓存结果超过 1。','action':'从 F1、F2、F3 原始组分值重新按单条记录归一化，三组分之和核对为 100%。'},
        {'id':'A4','severity':'已修复','title':'过氧化氢显示子集遗漏两条记录','evidence':'原始 A:B 表包含 CK-5=5.12、B2-6=5.98，D:E 显示区未保留这两条。','action':'全部保留；另外展示与显示子集结果的敏感性对照。'},
        {'id':'A5','severity':'待核对','title':'超氧阴离子的量纲','evidence':'工作簿 E1 标注 µmol/g FW，论文结果段使用 U/g FW。','action':'图中保留工作簿单位并加标记；数值比较与单位核对情况一并说明。'},
        {'id':'A6','severity':'待核对','title':'亚细胞绝对量的定量与回收率','evidence':'整体 Cd 来自干样，亚细胞组分按鲜样质量归一化。地上部各组分之和与整体干样浓度的数量级关系还需原始定容、稀释和校准记录解释。','action':'展示恢复组分内部的构成比，保留 63 个组分测量值供核查；绝对量的物料平衡结论暂待核对。'},
        {'id':'A7','severity':'已修复','title':'论文部分百分比及组别文字与原表不一致','evidence':'论文地上部 B2 镉降幅写 32.4%；原始 K2:K13 可重新计算。根细胞器 B2 数值在正文也出现组别错配。','action':'所有网页数字均从当前源数据重算，并提供对照表。'},
        {'id':'A8','severity':'已拦截','title':'机制与累积总量的证据边界','evidence':'已测浓度、鲜重、氧化指标和分离组分；缺少吸收通量、器官干物质量和功能性中介干预。','action':'结论限定于测得的响应；将细胞壁固持表述为相容的解释，区分浓度下降与总吸收量下降。'},
    ]
    dataset={
        'project':{'title':'硼砂处理下白菜镉响应的可复现分析','author':'王晓楠','github':'134343510','date':'2026-12-17','repo':'borax-cadmium-ai4s','pots_per_group':6,'doses':{'CK':0,'B1':5,'B2':10},'dose_unit':'mg borax/kg soil (thesis treatment labels)'},
        'methods':{'sample_unit':'盆，依据用户确认；每个指标使用可用测量子集','main_summary':'算术均值与双侧 95% Student t 置信区间','fraction_summary':'恢复组分内比例的算术均值与 SD','test':'双侧 Welch 独立样本 t 检验；18 项 CK 对照比较共同作 Holm 校正','inference_scope':'探索性分析，依赖独立盆和均值推断假设；小样本、测量子集选择及原始定量元数据构成限制','pairing':'跨指标按可用值分析，未建立跨测定配对相关或机制中介模型'},
        'endpoints':[dict(zip(['metric','tissue','label','english','unit'],row)) for row in ENDPOINTS],
        'palette':COLOURS,'observations':records,'summaries':summary_rows,'contrasts':effects,'fractions':fractions,'fraction_summaries':fraction_summary,'h2o2_sensitivity':sensitivity,'audits':audits,'figure_checks':figure_checks,
        'highlights':{key:effect_lookup[args]['percent_change'] for key,args in {'root_cd':('cd_concentration','root','B2'),'shoot_cd':('cd_concentration','shoot','B2'),'shoot_weight':('fresh_weight','shoot','B2'),'mda':('mda','shoot','B2')}.items()},
        'reproduction':{'python':platform.python_version(),'numpy':np.__version__,'scipy':scipy.__version__,'matplotlib':matplotlib.__version__,'observations_sha256':hashlib.sha256(observations_path.read_bytes()).hexdigest()},
    }
    encoded=json.dumps(dataset,ensure_ascii=False,indent=2,allow_nan=False)
    (output/'analysis.json').write_text(encoded,encoding='utf-8')
    (ROOT/'docs/data/analysis.json').write_text(encoded,encoding='utf-8')
    (ROOT/'docs/data/analysis-data.js').write_text('window.AI4S_DATA = '+json.dumps(dataset,ensure_ascii=False,allow_nan=False)+';\n',encoding='utf-8')
    write_csv(ROOT/'docs/data/observations.csv',records)
    write_csv(ROOT/'docs/data/contrasts.csv',effects)
    write_csv(ROOT/'docs/data/fraction_shares.csv',fractions)
    (output/'validation.json').write_text(json.dumps({'source_records':len(records),'derived_fraction_values':len(fractions),'main_comparisons':len(effects),'holm_family':18,'all_numbers_finite':True,'max_fraction_sum_error':max(abs(sum(r['value'] for r in fractions if (r['tissue'],r['record_id'])==(tissue,record_id))-100) for tissue,record_id in {(r['tissue'],r['record_id']) for r in fractions}),'figure_checks':figure_checks},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'highlights':dataset['highlights'],'h2o2_sensitivity':sensitivity,'figures':figure_checks,'holm_significant':sum(r['p_holm']<0.05 for r in effects)},ensure_ascii=True,indent=2))


if __name__=='__main__':
    main()
