from __future__ import annotations

import sys
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import auto_scheduler  # noqa: E402
import ncs_register  # noqa: E402


def main() -> None:
    config = ncs_register._load_config()
    assert isinstance(config, dict)
    for key in ("proxy", "mail_provider", "ak_file", "rk_file", "token_json_dir"):
        assert key in config, f"Missing config key: {key}"

    scheduler_config = auto_scheduler._load_account_count_config()
    assert isinstance(scheduler_config, dict)
    assert "token_json_dir" in scheduler_config

    preview = auto_scheduler.build_register_input(
        {
            "proxy": str(config.get("proxy", "")),
            "preflight": "n",
            "cpa_cleanup": "n",
            "total_accounts": 2,
            "max_workers": 1,
            "cpa_upload_every_n": 1,
        },
        scheduler_config,
    )
    lines = [line for line in preview.splitlines() if line.strip()]
    assert len(lines) >= 4, "Scheduler stdin preview is unexpectedly short."

    print("smoke-ok")


if __name__ == "__main__":
    main()
