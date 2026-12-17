'use strict';

const data = window.AI4S_DATA;
const groups = ['CK', 'B1', 'B2'];
const symbols = { CK: 'circle', B1: 'square', B2: 'triangle-up' };
const selector = document.getElementById('metric-select');
const observationsToggle = document.getElementById('show-observations');
const plot = document.getElementById('main-plot');
const number = (value) =>
  new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 4 }).format(value);
const percentage = (value) =>
  `${value < 0 ? '−' : '+'}${Math.abs(value).toFixed(1)}%`;
const pvalue = (value) => (value < 0.001 ? '<0.001' : value.toFixed(3));

function findSummary(endpoint, group) {
  return data.summaries.find(
    (item) =>
      item.metric === endpoint.metric &&
      item.tissue === endpoint.tissue &&
      item.group === group,
  );
}

function renderEndpoint() {
  const endpoint = data.endpoints[Number(selector.value)];
  const records = data.observations.filter(
    (item) =>
      item.metric === endpoint.metric && item.tissue === endpoint.tissue,
  );
  const contrast = data.contrasts.find(
    (item) =>
      item.metric === endpoint.metric &&
      item.tissue === endpoint.tissue &&
      item.group === 'B2',
  );
  const traces = [];
  for (const [position, group] of groups.entries()) {
    const items = records.filter((item) => item.group === group);
    const summary = findSummary(endpoint, group);
    if (observationsToggle.checked) {
      traces.push({
        type: 'scatter',
        mode: 'markers',
        name: group,
        x: items.map(
          (_, i) =>
            position - 0.14 + (i * 0.28) / Math.max(1, items.length - 1),
        ),
        y: items.map((item) => item.value),
        customdata: items.map((item) => [
          item.record_id,
          item.source_sheet,
          item.source_cell,
        ]),
        marker: {
          color: data.palette[group],
          symbol: symbols[group],
          size: 10,
          line: { color: '#fff', width: 0.7 },
          opacity: 0.82,
        },
        hovertemplate: `<b>%{customdata[0]}</b><br>%{y:.5g} ${endpoint.unit}<br>%{customdata[1]}!%{customdata[2]}<extra></extra>`,
        showlegend: false,
      });
    }
    traces.push({
      type: 'scatter',
      mode: 'markers',
      name: `${group} 均值`,
      x: [position + 0.23],
      y: [summary.mean],
      error_y: {
        type: 'data',
        symmetric: false,
        array: [summary.ci_high - summary.mean],
        arrayminus: [summary.mean - summary.ci_low],
        color: data.palette[group],
        thickness: 1.8,
        width: 5,
      },
      marker: {
        color: data.palette[group],
        symbol: 'line-ew',
        size: 15,
        line: { width: 2, color: data.palette[group] },
      },
      customdata: [[summary.n, summary.ci_low, summary.ci_high]],
      hovertemplate: `<b>${group} 均值</b><br>%{y:.5g} ${endpoint.unit}<br>95% CI [%{customdata[1]:.5g}, %{customdata[2]:.5g}]<br>n=%{customdata[0]}<extra></extra>`,
      showlegend: false,
    });
  }
  const maximum = Math.max(
    ...records.map((item) => item.value),
    ...groups.map((group) => findSummary(endpoint, group).ci_high),
  );
  const mobile = window.innerWidth < 760;
  const layout = {
    margin: { l: mobile ? 66 : 78, r: 22, t: 40, b: 67 },
    font: {
      family: 'DM Sans, Microsoft YaHei, sans-serif',
      size: 11,
      color: '#455c50',
    },
    paper_bgcolor: '#fff',
    plot_bgcolor: '#fff',
    showlegend: false,
    xaxis: {
      range: [-0.5, 2.6],
      tickvals: [0, 1, 2],
      ticktext: groups.map(
        (group) => `${group}<br>n=${findSummary(endpoint, group).n}`,
      ),
      showgrid: false,
      zeroline: false,
      showline: true,
      linecolor: '#708278',
      ticks: 'outside',
      ticklen: 4,
      fixedrange: false,
    },
    yaxis: {
      title: { text: endpoint.unit, font: { size: 11 }, standoff: 12 },
      range: [0, maximum * 1.14],
      showgrid: true,
      gridcolor: '#edf1eb',
      zeroline: false,
      showline: true,
      linecolor: '#708278',
      ticks: 'outside',
      ticklen: 4,
      nticks: 5,
    },
    title: {
      text: endpoint.label,
      font: { size: 13, color: '#203d34' },
      x: 0.1,
      xanchor: 'left',
    },
    hoverlabel: { bgcolor: '#fff', font: { size: 11 } },
    dragmode: 'zoom',
  };
  Plotly.react(plot, traces, layout, {
    responsive: true,
    displaylogo: false,
    displayModeBar: false,
  });
  document.getElementById('effect-change').textContent = percentage(
    contrast.percent_change,
  );
  document.getElementById('effect-statement').textContent =
    `${endpoint.label}均值由 ${number(contrast.control_mean)} 变为 ${number(contrast.treatment_mean)} ${endpoint.unit}。`;
  const detail = document.getElementById('effect-detail');
  detail.replaceChildren();
  const details = [
    ['均值差', number(contrast.difference)],
    [
      '差值 95% CI',
      `[${number(contrast.ci_low)}, ${number(contrast.ci_high)}]`,
    ],
    ['Holm 校正 P', pvalue(contrast.p_holm)],
    ['CK / B2 样本数', `${contrast.n_control} / ${contrast.n_treatment}`],
  ];
  for (const [label, value] of details) {
    const dt = document.createElement('dt');
    dt.textContent = label;
    const dd = document.createElement('dd');
    dd.textContent = value;
    detail.append(dt, dd);
  }
  const caption =
    endpoint.metric === 'superoxide'
      ? '全部原始观测；单位依工作簿，论文正文使用 U/g FW，量纲仍需核对。侧置横线为均值，误差线为 95% t 区间。'
      : '各点对应测得的盆样本。侧置横线为均值，误差线为双侧 95% t 置信区间；横向偏移仅用于防止重叠。';
  document.getElementById('plot-caption').textContent = caption;
  const table = document.getElementById('observation-table');
  table.replaceChildren();
  for (const record of records) {
    const row = document.createElement('tr');
    for (const value of [
      record.group,
      record.record_id,
      number(record.value),
      record.source_sheet,
      record.source_cell,
    ]) {
      const cell = document.createElement('td');
      cell.textContent = value;
      row.append(cell);
    }
    table.append(row);
  }
  plot.setAttribute(
    'aria-label',
    `${endpoint.label}，三个处理各 ${findSummary(endpoint, 'CK').n} 个观测值，B2 相对 CK 变化 ${percentage(contrast.percent_change)}。原始数据可在下方表格中读取。`,
  );
}

for (const [index, endpoint] of data.endpoints.entries()) {
  const option = document.createElement('option');
  option.value = String(index);
  option.textContent = endpoint.label;
  selector.append(option);
}
selector.value = '3';
selector.addEventListener('change', renderEndpoint);
observationsToggle.addEventListener('change', renderEndpoint);
renderEndpoint();

document.getElementById('hero-growth').innerHTML =
  `${percentage(data.highlights.shoot_weight).replace('%', '')}<span>%</span>`;
document.getElementById('hero-cd').innerHTML =
  `${percentage(data.highlights.shoot_cd).replace('%', '')}<span>%</span>`;
document.getElementById('subset-change').textContent = percentage(
  data.h2o2_sensitivity.workbook_display_subset.percent_change,
);
document.getElementById('all-change').textContent = percentage(
  data.h2o2_sensitivity.all_primary_records.percent_change,
);
document.getElementById('oxidative-summary').textContent =
  `B2 相对 CK 的 MDA 均值下降 ${Math.abs(data.highlights.mda).toFixed(1)}%，保留全部记录后的 H₂O₂ 均值下降 ${Math.abs(data.h2o2_sensitivity.all_primary_records.percent_change).toFixed(1)}%。`;

const auditList = document.getElementById('audit-list');
for (const item of data.audits) {
  const details = document.createElement('details');
  details.className = 'audit-row';
  const summary = document.createElement('summary');
  const status = document.createElement('span');
  status.className = `audit-status${item.severity === '待核对' ? ' pending' : ''}`;
  status.textContent = item.severity;
  const title = document.createElement('span');
  title.textContent = item.title;
  summary.append(status, title);
  const evidence = document.createElement('p');
  evidence.textContent = item.evidence;
  const action = document.createElement('p');
  action.textContent = item.action;
  details.append(summary, evidence, action);
  auditList.append(details);
}
