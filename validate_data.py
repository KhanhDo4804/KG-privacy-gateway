"""Kiểm tra W1–W6 trên dữ liệu hai khóa của công ty giả lập, hoặc V1–V6 trên bản v3.1."""
import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from company_rag import two_key_dataset, two_key_validation, v3_dataset, v3_validation


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("v3", "v3.1"), default="v3")
    parser.add_argument("--seed", type=int, help="Seed khi dùng thư mục dữ liệu mặc định")
    parser.add_argument("--variant")
    parser.add_argument("--data", "--out", type=Path)
    parser.add_argument("--report-dir", type=Path)
    args = parser.parse_args()
    try:
        legacy = args.profile == "v3.1"
        plan = v3_dataset.PLAN if legacy else two_key_dataset.PLAN
        seed = args.seed if args.seed is not None else json.loads(plan.read_bytes())["default_seed"]
        variant = args.variant or two_key_dataset.STANDARD
        if legacy:
            if variant != two_key_dataset.STANDARD:
                parser.error("Biến thể quy mô chỉ áp dụng cho profile v3.")
            result = v3_validation.validate_dataset(args.data or v3_dataset.DEFAULT_OUTPUT / str(seed), reproduce=True)
            report_prefix = "data_profile"
        else:
            dataset = args.data or two_key_dataset.destination_for(seed, variant)
            result = two_key_validation.validate_dataset(dataset, reproduce=True)
            if args.variant is not None and result["variant"] != variant:
                parser.error("Biến thể được yêu cầu không khớp manifest.")
            variant = result["variant"]
            report_prefix = "two_key_profile"
        if args.seed is not None and result["seed"] != args.seed:
            parser.error("Seed được yêu cầu không khớp manifest.")
        profile = result.pop("data_profile")
        default_reports = v3_dataset.legacy_report_path(v3_dataset.ROOT) if legacy else v3_dataset.ROOT / "reports/v3"
        report_dir = args.report_dir or default_reports
        report_dir.mkdir(parents=True, exist_ok=True)
        suffix = "" if variant == two_key_dataset.STANDARD else f"_{variant}"
        report = report_dir / f'{report_prefix}_{result["seed"]}{suffix}.json'
        with NamedTemporaryFile(mode="wb", dir=report_dir, prefix=".profile-", delete=False) as pending:
            path = Path(pending.name)
            pending.write((json.dumps(profile, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"))
        try:
            path.replace(report)
        finally:
            path.unlink(missing_ok=True)
        result["report"] = str(report)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Kiểm tra thất bại. {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
