"""Command-line interface for Bedrock2Java Converter."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from converter.pipeline import analyze_addon, convert_addon
from converter.validation.validator import ProjectValidator
from converter.version_adapters import DEFAULT_MC_VERSION, SUPPORTED_LOADERS, list_supported_mc_versions


def _print_summary_table(result_dict: dict) -> None:
    print("\nConversion Summary:")
    print(f"{'Feature':<18} | {'Status':<20} | Details")
    print("-" * 72)
    for row in result_dict["summary"]:
        print(f"{row['feature']:<18} | {row['status']:<20} | {row['details']}")
    print()


def cmd_analyze(args: argparse.Namespace) -> int:
    _addon, report = analyze_addon(args.input)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
        return 0
    print(f"\nAddon: {report.display_name} (mod_id={report.mod_id}, version={report.version})")
    print(f"Description: {report.description}")
    print("\nDetected Features:")
    for cat in report.categories:
        if cat.count > 0:
            print(f"  - {cat.category}: {cat.count} (supported={cat.supported}, partial={cat.partial}, unsupported={cat.unsupported})")
    if report.parse_errors:
        print("\nParse Errors:")
        for err in report.parse_errors:
            print(f"  [!] {err}")
    return 0


def cmd_convert(args: argparse.Namespace) -> int:
    res = convert_addon(
        input_path=args.input,
        output_root=args.out,
        loader=args.loader,
        mc_version=args.mc_version,
        compile_jar=args.compile,
        ai_assist=args.ai_assist,
        on_log=lambda m: print(f"[b2j] {m}"),
    )
    _print_summary_table(res.to_dict())
    if res.validation:
        print(f"Validation: {'PASSED' if res.validation.passed else 'FAILED'} ({res.validation.error_count} errors, {res.validation.warning_count} warnings)")
    if args.compile:
        print(f"Compilation: {'SUCCESS' if res.compiled else 'FAILED'}")
        if res.jar_path:
            print(f"JAR: {res.jar_path}")
    print(f"Project directory: {res.output_dir}")
    if res.validation and not res.validation.passed:
        return 1
    if args.compile and not res.compiled:
        return 2
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    proj = Path(args.project_dir)
    validator = ProjectValidator()
    mod_id = args.mod_id or proj.name
    report = validator.validate(proj, mod_id, args.loader, args.mc_version)
    print(json.dumps(report.to_dict(), indent=2))
    return 0 if report.passed else 1


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn
    uvicorn.run("web.app:app", host=args.host, port=args.port, reload=args.reload)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bedrock2java",
        description="Convert Minecraft Bedrock Edition addons (.mcaddon, .mcpack, .zip, folder) into Java Edition mods.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="Analyze a Bedrock addon and list detected features.")
    p_analyze.add_argument("input", help="Path to .mcaddon, .mcpack, .zip, or extracted addon folder")
    p_analyze.add_argument("--json", action="store_true", help="Output analysis as JSON")
    p_analyze.set_defaults(func=cmd_analyze)

    p_convert = sub.add_parser("convert", help="Convert a Bedrock addon into a Java mod project.")
    p_convert.add_argument("input", help="Path to .mcaddon, .mcpack, .zip, or extracted addon folder")
    p_convert.add_argument("--loader", choices=SUPPORTED_LOADERS, default="fabric", help="Target mod loader")
    p_convert.add_argument("--mc-version", choices=list_supported_mc_versions(), default=DEFAULT_MC_VERSION, help="Target Minecraft Java version")
    p_convert.add_argument("--out", default="output", help="Root output directory")
    p_convert.add_argument("--compile", action="store_true", help="Compile the generated mod into a .jar using Gradle")
    p_convert.add_argument("--ai-assist", action="store_true", default=True, help="Enable AI-assisted suggestions for unsupported features")
    p_convert.add_argument("--no-ai-assist", action="store_false", dest="ai_assist", help="Disable AI-assisted suggestions")
    p_convert.set_defaults(func=cmd_convert)

    p_val = sub.add_parser("validate", help="Validate an existing converted Java mod project.")
    p_val.add_argument("project_dir", help="Path to generated Java mod project")
    p_val.add_argument("--loader", choices=SUPPORTED_LOADERS, default="fabric")
    p_val.add_argument("--mc-version", choices=list_supported_mc_versions(), default=DEFAULT_MC_VERSION)
    p_val.add_argument("--mod-id", default="")
    p_val.set_defaults(func=cmd_validate)

    p_serve = sub.add_parser("serve", help="Start the local Web UI conversion server.")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--reload", action="store_true")
    p_serve.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
