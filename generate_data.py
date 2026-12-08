"""Sinh dữ liệu mô phỏng Công ty Minh Hòa v3."""
import argparse
import json

from company_rag import two_key_dataset, v3_dataset


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("v3", "v3.1"), default="v3")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--variant", default=two_key_dataset.STANDARD)
    parser.add_argument("--out")
    args = parser.parse_args()
    try:
        if args.profile == "v3.1":
            if args.variant != two_key_dataset.STANDARD:
                parser.error("Biến thể quy mô chỉ áp dụng cho profile v3.")
            manifest = v3_dataset.generate(args.seed, args.out)
            destination = v3_dataset.DEFAULT_OUTPUT / str(manifest["seed"])
        else:
            manifest = two_key_dataset.generate(args.seed, args.out, args.variant)
            destination = two_key_dataset.destination_for(manifest["seed"], args.variant)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Sinh dữ liệu thất bại. {error}\n")
    print(json.dumps({"status": "generated", "profile": args.profile, "seed": manifest["seed"],
                      "variant": args.variant, "data": str(args.out or destination),
                      "plan_sha256": manifest["plan_sha256"], "files": len(manifest["files"])},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
