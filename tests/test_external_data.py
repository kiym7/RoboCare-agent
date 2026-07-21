import csv
from pathlib import Path

from agent.tools.agent_tools import load_external_data


def test_load_external_data_preserves_quoted_commas_and_newlines(tmp_path: Path):
    path = tmp_path / "records.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["用户ID", "特征", "清洁效率", "耗材", "对比", "时间"])
        writer.writerow(
            [
                "1001",
                "公寓, 木地板",
                "覆盖率:85%\n日均:45㎡",
                "滤网:40%",
                "优于65%",
                "2025-01",
            ]
        )

    data = load_external_data(path)

    assert data["1001"]["2025-01"]["特征"] == "公寓, 木地板"
    assert data["1001"]["2025-01"]["清洁效率"] == "覆盖率:85%\n日均:45㎡"
