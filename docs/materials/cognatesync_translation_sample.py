"""CognateSyncの翻訳対象を確認するための小さな在庫管理サンプル。"""

from dataclasses import dataclass


APP_TITLE = "備品在庫管理"
MENU_DASHBOARD = "ダッシュボード"
LABEL_INVENTORY = "在庫一覧"
BUTTON_SAVE = "変更を保存"
SEARCH_ARIA_LABEL = "在庫検索"

EMPTY_MESSAGE = "表示する備品がありません。"
SAVED_MESSAGE = "{count}件の備品を保存しました。"
DELETE_CONFIRMATION = "選択した{count}件の備品を削除します。よろしいですか？"
NETWORK_ERROR = "保存に失敗しました。通信環境を確認して、もう一度お試しください。"
LOG_START = "在庫更新処理を開始します。"


@dataclass
class Equipment:
    """画面に表示する備品レコードを表す。"""

    name: str
    stock: int
    status: str


def find_low_stock(items: list[Equipment], threshold: int) -> list[Equipment]:
    """在庫数が閾値以下の備品を抽出する。

    Args:
        items: 備品レコードの一覧。
        threshold: 警告を表示する在庫数の閾値。

    Returns:
        警告対象の備品レコードの一覧。
    """
    # 予約済みの備品も、実在庫が少なければ警告対象に含める
    return [item for item in items if item.stock <= threshold]


def render_delete_confirmation(count: int) -> str:
    """利用者に表示する削除確認メッセージを組み立てる。"""
    # 0件のときは画面を表示せず、呼び出し元でエラーにする
    if count <= 0:
        raise ValueError("削除対象を1件以上選択してください。")
    return DELETE_CONFIRMATION.format(count=count)


def should_retry(status: str) -> bool:
    """保存処理を再試行できるか判定する。"""
    # status == "reserved" は予約済みを表す内部値なので翻訳しない
    return status in {"pending", "failed"}
