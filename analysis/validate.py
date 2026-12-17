"""Cross-check published numerical results against source CSV and SciPy routines."""

import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

from scipy import stats


ROOT=Path(__file__).resolve().parents[1]


def main():
    with (ROOT/'data/observations.csv').open(encoding='utf-8-sig',newline='') as stream:
        records=list(csv.DictReader(stream))
    groups=defaultdict(list)
    unique=set()
    for record in records:
        key=(record['metric'],record['tissue'],record['group'])
        identity=(*key,record['record_id'])
        assert identity not in unique,identity
        unique.add(identity)
        groups[key].append(float(record['value']))
    result=json.loads((ROOT/'results/analysis.json').read_text(encoding='utf-8'))
    for summary in result['summaries']:
        values=groups[(summary['metric'],summary['tissue'],summary['group'])]
        assert summary['n']==len(values)
        assert math.isclose(summary['mean'],statistics.mean(values),rel_tol=1e-12)
        assert math.isclose(summary['sd'],statistics.stdev(values),rel_tol=1e-12)
    for contrast in result['contrasts']:
        a=groups[(contrast['metric'],contrast['tissue'],contrast['group'])]
        b=groups[(contrast['metric'],contrast['tissue'],'CK')]
        test=stats.ttest_ind(a,b,equal_var=False)
        interval=test.confidence_interval(0.95)
        assert math.isclose(contrast['p_raw'],float(test.pvalue),rel_tol=1e-10)
        assert math.isclose(contrast['ci_low'],float(interval.low),rel_tol=1e-10,abs_tol=1e-12)
        assert math.isclose(contrast['ci_high'],float(interval.high),rel_tol=1e-10,abs_tol=1e-12)
    fraction_sums=defaultdict(float)
    for record in result['fractions']:
        assert 0<=record['value']<=100
        fraction_sums[(record['tissue'],record['group'],record['record_id'])]+=record['value']
    assert all(math.isclose(total,100,abs_tol=1e-10) for total in fraction_sums.values())
    assert not any(item['text_outside_canvas'] for item in result['figure_checks'])
    raw=json.loads((ROOT/'results/validation.json').read_text(encoding='utf-8'))
    raw.update({'unique_measurements_checked':len(unique),'means_sd_independently_checked':len(result['summaries']),'contrasts_cross_checked_with_scipy_ttest_ind':len(result['contrasts']),'fraction_sample_sums_checked':len(fraction_sums),'status':'passed'})
    (ROOT/'results/validation.json').write_text(json.dumps(raw,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({key:raw[key] for key in ['status','unique_measurements_checked','means_sd_independently_checked','contrasts_cross_checked_with_scipy_ttest_ind','fraction_sample_sums_checked']},indent=2))


if __name__=='__main__':
    main()
