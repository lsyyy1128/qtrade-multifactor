from __future__ import annotations

from qtrade.cli import build_parser


def test_cli_defaults_to_final_config() -> None:
    args = build_parser().parse_args([])
    assert args.config == "configs/final.json"
    assert args.grid is False
