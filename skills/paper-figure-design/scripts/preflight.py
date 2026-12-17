#!/usr/bin/env python3
"""Check declared figure specifications. Requires Python 3.10+ standard library."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any


MARKS = {
    "bar", "dot", "interval", "line", "scatter", "heatmap",
    "image", "diagram", "distribution", "other",
}
SCALES = {"linear", "log", "symlog", "categorical", "date", "other"}
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
BOOLEAN_FIELDS = {
    "inference", "dependence_handled", "connects_observations",
    "pairing_verified", "error_bars", "scale_bar_required",
    "scale_bar_present", "source_traceable",
}
TEXT_FIELDS = {
    "independent_unit", "analysis_unit", "interval_definition",
    "shared_y_group", "shared_colour_group",
}


def issue(findings: list, severity: str, location: str, message: str) -> None:
    findings.append({
        "severity": severity,
        "location": location,
        "message": message,
    })


def finite_number(value: Any) -> bool:
    return (
        isinstance(value, int) and not isinstance(value, bool)
        or isinstance(value, float) and math.isfinite(value)
    )


def valid_limits(value: Any) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(finite_number(item) for item in value)
        and value[0] != value[1]
    )


def check_colours(value: Any, location: str, findings: list) -> dict:
    if not isinstance(value, dict):
        issue(findings, "BLOCK", location, "Colour mapping must be an object.")
        return {}
    result = {}
    for name, colour in value.items():
        if not name.strip() or not isinstance(colour, str) or not COLOUR.fullmatch(colour):
            issue(findings, "BLOCK", location, "Use nonempty category names and #RRGGBB colours.")
        else:
            result[name] = colour.upper()
    return result


def check_axis(value: Any, location: str, findings: list) -> dict:
    if not isinstance(value, dict):
        issue(findings, "BLOCK", location, "Axis declaration must be an object.")
        return {}
    if not isinstance(value.get("label"), str) or not value["label"].strip():
        issue(findings, "WARN", location, "Verify the rendered axis label.")
    scale = value.get("scale")
    if not isinstance(scale, str) or scale not in SCALES:
        issue(findings, "BLOCK", location, "Declare a supported axis scale.")
    if scale in ("linear", "log", "symlog"):
        if not isinstance(value.get("unit"), str) or not value["unit"].strip():
            issue(findings, "WARN", location, "Declare the unit, including dimensionless quantities.")
    if "limits" in value:
        limits = value["limits"]
        if not valid_limits(limits):
            issue(findings, "BLOCK", location, "Limits must be two distinct finite numbers.")
        elif scale == "log" and min(limits) <= 0:
            issue(findings, "BLOCK", location, "Log-axis limits must be positive.")
    if "nonpositive_values" in value:
        count = value["nonpositive_values"]
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            issue(findings, "BLOCK", location, "nonpositive_values must be a nonnegative integer.")
        elif count and scale == "log":
            handling = value.get("nonpositive_handling")
            if not isinstance(handling, str) or not handling.strip():
                issue(findings, "BLOCK", location, "Explain and verify handling of nonpositive data.")
    return value


def compare_shared(groups: dict, name: str, panel_id: str, signature: Any, findings: list) -> None:
    if name in groups and groups[name][1] != signature:
        first_id = groups[name][0]
        issue(findings, "BLOCK", panel_id, f"Declared shared mapping differs from panel {first_id}.")
    else:
        groups[name] = (panel_id, signature)


def check_spec(spec: Any) -> list[dict]:
    findings: list[dict] = []
    if not isinstance(spec, dict):
        issue(findings, "BLOCK", "document", "The specification must be an object.")
        return findings
    for field in ("figure_id", "claim"):
        if not isinstance(spec.get(field), str) or not spec[field].strip():
            issue(findings, "BLOCK", field, "A nonempty text value is required.")
    panels = spec.get("panels")
    if not isinstance(panels, list) or not panels:
        issue(findings, "BLOCK", "panels", "A nonempty panel array is required.")
        return findings
    palette = check_colours(spec.get("palette", {}), "palette", findings)
    observed_colours = dict(palette)
    identifiers: set[str] = set()
    shared_y: dict = {}
    shared_colour: dict = {}
    for index, panel in enumerate(panels):
        location = f"panels[{index}]"
        if not isinstance(panel, dict):
            issue(findings, "BLOCK", location, "Each panel must be an object.")
            continue
        panel_id = panel.get("id")
        if not isinstance(panel_id, str) or not panel_id.strip():
            issue(findings, "BLOCK", location, "A nonempty panel id is required.")
        else:
            location = panel_id
            if panel_id in identifiers:
                issue(findings, "BLOCK", location, "Panel ids must be unique.")
            identifiers.add(panel_id)
        mark = panel.get("mark")
        if not isinstance(mark, str) or mark not in MARKS:
            issue(findings, "BLOCK", location, "Declare a supported panel mark.")
        if not isinstance(panel.get("evidence"), str) or not panel["evidence"].strip():
            issue(findings, "BLOCK", location, "Describe the panel evidence and its source.")
        for field in BOOLEAN_FIELDS.intersection(panel):
            if not isinstance(panel[field], bool):
                issue(findings, "BLOCK", location, f"{field} must be true or false.")
        for field in TEXT_FIELDS.intersection(panel):
            if not isinstance(panel[field], str):
                issue(findings, "BLOCK", location, f"{field} must be text.")
        axes = {}
        for axis_name in ("x", "y"):
            if axis_name in panel:
                axes[axis_name] = check_axis(panel[axis_name], f"{location}.{axis_name}", findings)
        if mark in ("bar", "dot", "interval", "line", "scatter", "distribution"):
            for axis_name in ("x", "y"):
                if axis_name not in axes:
                    issue(findings, "WARN", location, f"Verify and declare the {axis_name} axis.")
        if mark == "bar":
            value_axis = panel.get("value_axis", "y")
            semantics = panel.get("bar_semantics", "magnitude")
            if value_axis not in ("x", "y"):
                issue(findings, "BLOCK", location, "Bar value_axis must be x or y.")
                axis = {}
            else:
                axis = axes.get(value_axis, {})
            if semantics not in ("magnitude", "deviation", "interval"):
                issue(findings, "BLOCK", location, "Unknown bar_semantics.")
            baseline = panel.get("baseline", 0 if semantics == "magnitude" else None)
            if semantics in ("magnitude", "deviation") and not finite_number(baseline):
                issue(findings, "WARN", location, "Declare the meaningful numeric bar baseline.")
            limits = axis.get("limits")
            if semantics == "magnitude" and finite_number(baseline) and baseline != 0:
                issue(findings, "BLOCK", location, "Magnitude bars require a zero baseline.")
            if finite_number(baseline) and valid_limits(limits) and not min(limits) <= baseline <= max(limits):
                issue(findings, "BLOCK", location, "Bar baseline is outside the displayed limits.")
            if semantics == "magnitude" and axis.get("scale") == "log":
                issue(findings, "BLOCK", location, "A zero-baseline magnitude bar cannot use a log value axis.")
            if not valid_limits(limits):
                issue(findings, "WARN", location, "Declare bar value-axis limits for baseline review.")
        if panel.get("inference") is True:
            independent = panel.get("independent_unit")
            analysis = panel.get("analysis_unit")
            if not independent or not analysis:
                issue(findings, "WARN", location, "Verify independent and analysis units for inference.")
            elif independent != analysis:
                handled = panel.get("dependence_handled")
                if handled is False:
                    issue(findings, "BLOCK", location, "Analysis uses a different unit without handling dependence.")
                elif handled is not True:
                    issue(findings, "WARN", location, "Verify aggregation or a model for the sampling hierarchy.")
        if panel.get("connects_observations") is True:
            pairing = panel.get("pairing_verified")
            if pairing is False:
                issue(findings, "BLOCK", location, "Connected observations require verified pairing or identity.")
            elif pairing is not True:
                issue(findings, "WARN", location, "Verify the identities represented by connecting lines.")
        if panel.get("error_bars") is True:
            definition = panel.get("interval_definition")
            if not isinstance(definition, str) or not definition.strip():
                issue(findings, "WARN", location, "Define the interval, level where applicable, and sampling unit.")
        colours = check_colours(panel.get("group_colours", {}), f"{location}.group_colours", findings)
        for category, colour in colours.items():
            if category in observed_colours and observed_colours[category] != colour:
                issue(findings, "BLOCK", location, f"Category colour conflicts with the declared mapping for {category}.")
            else:
                observed_colours[category] = colour
        y_group = panel.get("shared_y_group")
        if isinstance(y_group, str) and y_group:
            axis = axes.get("y", {})
            if not valid_limits(axis.get("limits")) or not axis.get("unit"):
                issue(findings, "WARN", location, "Declare units and numeric limits to verify shared y mapping.")
            else:
                signature = [axis.get("scale"), axis["unit"], axis["limits"]]
                compare_shared(shared_y, y_group, location, signature, findings)
        colour_scale = panel.get("colour_scale", {})
        if not isinstance(colour_scale, dict):
            issue(findings, "BLOCK", location, "colour_scale must be an object.")
            colour_scale = {}
        if "limits" in colour_scale and not valid_limits(colour_scale["limits"]):
            issue(findings, "BLOCK", location, "Colour limits must be two distinct finite numbers.")
        if "center" in colour_scale and not finite_number(colour_scale["center"]):
            issue(findings, "BLOCK", location, "Colour center must be finite.")
        for field in ("map", "unit", "transform"):
            if field in colour_scale and not isinstance(colour_scale[field], str):
                issue(findings, "BLOCK", location, f"colour_scale.{field} must be text.")
        colour_group = panel.get("shared_colour_group")
        if isinstance(colour_group, str) and colour_group:
            required = ("map", "unit", "transform", "limits")
            if any(not colour_scale.get(field) for field in required):
                issue(findings, "WARN", location, "Declare map, unit, transform and limits for shared colour mapping.")
            else:
                signature = [colour_scale.get(field) for field in (*required, "center")]
                compare_shared(shared_colour, colour_group, location, signature, findings)
        if mark == "image":
            if panel.get("source_traceable") is not True:
                issue(findings, "WARN", location, "Verify original image provenance and processing.")
            if panel.get("scale_bar_required") is True:
                if panel.get("scale_bar_present") is False:
                    issue(findings, "BLOCK", location, "A required scale bar is missing.")
                elif panel.get("scale_bar_present") is not True:
                    issue(findings, "WARN", location, "Verify the required scale bar.")
    return findings


def unique_object(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    raise ValueError(f"Non-finite JSON constant: {value}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="UTF-8 figure specification JSON")
    args = parser.parse_args()
    try:
        spec = json.loads(
            args.spec.read_text(encoding="utf-8-sig"),
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
        findings = check_spec(spec)
    except (OSError, ValueError, RecursionError) as error:
        findings = [{"severity": "BLOCK", "location": "input", "message": str(error)}]
    severities = {item["severity"] for item in findings}
    code = 2 if "BLOCK" in severities else 1 if "WARN" in severities else 0
    print(json.dumps({
        "scope": "declared_specification",
        "manual_review_required": True,
        "exit_code": code,
        "findings": findings,
    }, ensure_ascii=True, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
