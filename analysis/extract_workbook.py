"""Extract auditable observation tables from the user's original thesis workbook."""

import argparse
import csv
import hashlib
import json
import math
import re
from pathlib import Path

import openpyxl


ROOT = Path(__file__).resolve().parents[1]
FIELDS = ['metric', 'tissue', 'group', 'record_id', 'value', 'unit', 'source_sheet', 'source_cell', 'derivation']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', type=Path)
    args = parser.parse_args()
    values = openpyxl.load_workbook(args.workbook, data_only=True)
    formulas = openpyxl.load_workbook(args.workbook, data_only=False)
    records = []

    def add(sheet, row, id_column, value_column, metric, tissue, unit):
        label = str(values[sheet].cell(row, id_column).value).upper()
        match = re.fullmatch(r'(CK|B1|B2)-?(\d+)', label)
        if not match:
            raise ValueError(f'Unexpected record ID at {sheet}!{row}: {label}')
        group, number = match.groups()
        cell = values[sheet].cell(row, value_column)
        number_value = cell.value
        if not isinstance(number_value, (int, float)) or not math.isfinite(number_value):
            raise ValueError(f'Invalid measurement at {sheet}!{cell.coordinate}')
        formula = formulas[sheet][cell.coordinate].value
        records.append(dict(zip(FIELDS, [metric, tissue, group, f'{group}-{int(number)}', number_value, unit, sheet, cell.coordinate, formula if isinstance(formula, str) and formula.startswith('=') else 'as_recorded'])))

    for row in range(2, 20):
        add('白菜鲜重', row, 1, 2, 'fresh_weight', 'root', 'g')
        add('白菜鲜重', row, 1, 3, 'fresh_weight', 'shoot', 'g')
        add('叶片MDA', row, 1, 7, 'mda', 'shoot', 'µmol/g FW')
        add('叶片过氧化氢含量', row, 1, 2, 'h2o2', 'shoot', 'µmol/g FW')
        add('叶片超氧阴离子', row, 1, 5, 'superoxide', 'shoot', 'workbook µmol/g FW')
    for row in range(2, 14):
        for column, metric, tissue in [(5, 'cd_concentration', 'root'), (11, 'cd_concentration', 'shoot'), (6, 'b_concentration', 'root'), (12, 'b_concentration', 'shoot')]:
            add('根叶硼镉含量', row, 1, column, metric, tissue, 'µg/g DW' if metric == 'cd_concentration' else 'mg/kg DW')
    for row in range(16, 25):
        for column, metric in [(8, 'fraction_wall'), (9, 'fraction_organelle'), (10, 'fraction_soluble')]:
            add('镉亚细胞分布', row, 1, column, metric, 'root', 'workbook mg/kg fresh sample')
    for row in range(28, 40):
        for column, metric in [(12, 'fraction_wall'), (13, 'fraction_organelle'), (14, 'fraction_soluble')]:
            add('镉亚细胞分布', row, 1, column, metric, 'shoot', 'workbook mg/kg fresh sample')

    data = ROOT/'data'
    data.mkdir(exist_ok=True)
    with (data/'observations.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(records)

    checks = []
    for tissue, rows, mass_col, source_cols, result_cols in [
        ('root', range(16, 25), 2, [5, 6, 7], [8, 9, 10]),
        ('shoot', range(28, 40), 8, [9, 10, 11], [12, 13, 14]),
    ]:
        sheet = values['镉亚细胞分布']
        differences = []
        for row in rows:
            for concentration, result in zip(source_cols, result_cols):
                calculated = sheet.cell(row, concentration).value * 0.1 / sheet.cell(row, mass_col).value
                differences.append(abs(calculated-sheet.cell(row, result).value))
        checks.append({'name':f'{tissue}_fraction_formula_recalculation', 'n_values':len(differences), 'max_absolute_difference':max(differences), 'scope':'arithmetic only; dilution and calibration metadata require confirmation'})

    manifest = {
        'source_file': args.workbook.name,
        'sha256': hashlib.sha256(args.workbook.read_bytes()).hexdigest(),
        'records_extracted': len(records),
        'row_definition':'One recorded endpoint value from a pot experiment with 6 pots per treatment, as confirmed by the user on 2026-12-17. Actual available counts vary by assay. Cross-assay pairing is not assumed.',
        'extraction':'Values read from primary assay tables. Summary tables and Sheet1/Sheet2 are used for audit, not as added observations.',
        'formula_checks':checks,
        'audit_examples':[
            {'sheet':'Sheet1','cell':'E5','formula':str(formulas['Sheet1']['E5'].value),'effect':'An aggregate mean appears among potential sample rows.'},
            {'sheet':'Sheet1','cell':'J2','formula':str(formulas['Sheet1']['J2'].value),'effect':'The shoot wall fraction references column N (H2O2), producing a proportion above 1.'},
            {'sheet':'叶片过氧化氢含量','cells':'A2:B19 versus D2:E18','effect':'The display subset omits CK-5 and B2-6. All 18 primary records are retained.'},
            {'sheet':'叶片超氧阴离子','cell':'E1','value':str(values['叶片超氧阴离子']['E1'].value),'effect':'Workbook uses µmol/g FW, thesis prose uses U/g FW. The unit is explicitly flagged.'},
        ],
    }
    (data/'source_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'extracted_records':len(records),'source_sha256':manifest['sha256'],'formula_checks':checks},ensure_ascii=True,indent=2))


if __name__ == '__main__':
    main()
