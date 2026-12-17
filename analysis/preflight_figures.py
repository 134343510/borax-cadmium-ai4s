"""Invoke the custom SKILL preflight against the generated figure declarations."""

import json
import runpy
from pathlib import Path


ROOT=Path(__file__).resolve().parents[1]


def main():
    data=json.loads((ROOT/'results/analysis.json').read_text(encoding='utf-8'))
    checker=runpy.run_path(str(ROOT/'skills/paper-figure-design/scripts/preflight.py'))['check_spec']
    definitions={
        'fig1-growth-cadmium':[('fresh_weight','root'),('fresh_weight','shoot'),('cd_concentration','root'),('cd_concentration','shoot')],
        'fig2-oxidative-stress':[('mda','shoot'),('h2o2','shoot'),('superoxide','shoot')],
        'fig3-fraction-shares':[('fraction_wall_share','root'),('fraction_wall_share','shoot'),('fraction_organelle_share','root'),('fraction_organelle_share','shoot')],
        'fig4-boron':[('b_concentration','root'),('b_concentration','shoot')],
    }
    output=ROOT/'results/specs';output.mkdir(exist_ok=True)
    results=[]
    for name,endpoints in definitions.items():
        panels=[]
        for i,(metric,tissue) in enumerate(endpoints):
            fraction=metric.endswith('_share')
            summaries=data['fraction_summaries'] if fraction else data['summaries']
            items=[r for r in summaries if r['metric']==metric and r['tissue']==tissue]
            high=max(r['ci_high'] for r in items)*1.15
            unit='% of recovered Cd' if fraction else items[0]['unit']
            panel={'id':chr(97+i),'mark':'dot','evidence':f'data/observations.csv and results/analysis.json, {metric}, {tissue}',
                'x':{'label':'Treatment','scale':'categorical'},'y':{'label':metric+' ('+unit+')','unit':unit,'scale':'linear','limits':[0,high]},
                'group_colours':data['palette'],'inference':not fraction,'independent_unit':'pot','analysis_unit':'pot','error_bars':True,
                'interval_definition':'SD of recovered fraction proportions across recorded pots' if fraction else 'Two-sided 95% Student t confidence interval for the mean across measured pots'}
            if fraction:
                panel['y']['limits']=[0,100] if 'wall' in metric else [0,10]
                panel['shared_y_group']=metric
            panels.append(panel)
        spec={'figure_id':name,'claim':'Measured pot responses and their uncertainty, interpreted within the assay and metadata limitations.','palette':data['palette'],'panels':panels}
        (output/(name+'.json')).write_text(json.dumps(spec,ensure_ascii=False,indent=2),encoding='utf-8')
        findings=checker(spec)
        results.append({'figure':name,'findings':findings})
    report={'skill':'paper-figure-design','scope':'Declared design rules only. Source-data and rendered-file checks are recorded separately.','figures':results,'unresolved_data_issues':[r for r in data['audits'] if r['severity']=='待核对']}
    (ROOT/'results/preflight.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'figures_checked':len(results),'declared_rule_findings':sum(len(r['findings']) for r in results),'metadata_issues_retained':len(report['unresolved_data_issues'])},ensure_ascii=True))
    return 2 if any(r['findings'] for r in results) else 0


if __name__=='__main__':
    raise SystemExit(main())
