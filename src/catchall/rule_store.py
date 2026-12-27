import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def load_rules(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as error:
        raise ValueError(f"无法读取规则文件 {path}：{error}") from error


def save_rules(path, rules):
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete_on_close=False) as output:
            json.dump(rules, output, ensure_ascii=False, indent=2)
            output.close()
            Path(output.name).replace(path)
    except OSError as error:
        raise ValueError(f"无法保存 {path.name}：{error.strerror}") from error
