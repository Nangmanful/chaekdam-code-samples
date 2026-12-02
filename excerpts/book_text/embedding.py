"""임베딩 모델 (103 research R2) — 배치와 대화 서비스가 같은 설정으로 만든다.

모델 파일은 볼륨의 `models/` 아래에 있다. 배치가 받고, 대화 서비스는 **받지 않고 읽기만 한다**(실행
중에
인터넷에서 받지 않는다 — research R4).
"""

import os
from pathlib import Path

from ..model_loading import load_serialized

# e5 계열은 질문·대목에 접두사를 붙여야 제 성능이 난다(실험 설정 그대로)
_INSTRUCTIONS = {
    "intfloat/multilingual-e5-small": {
        "query_instruction": "query:",
        "text_instruction": "passage:",
    },
}


def models_dir(data_dir: str | Path) -> Path:
    return Path(data_dir) / "models"


def local_model_path(model_name: str, data_dir: str | Path) -> Path:
    """볼륨에 받아 둔 모델 파일의 자리(허브 캐시의 snapshot 폴더). **허브에 묻지 않는다.**

    배치가 `make_embed_model(offline=False)`로 받은 바로 그 파일을 가리킨다. 없으면 예외다 —
    실행 중에 받지 않는다(R4). 102 사용자 기억이 같은 모델 파일을 쓸 때 부른다(103 원문 기능의
    ON·OFF와 무관).

    `snapshot_download(local_files_only=True)`는 쓰지 않는다 — 허브 캐시가 저장소 전체 목록
    (`trees/`)을 알면 ONNX·OpenVINO처럼 추론에 안 쓰는 파일까지 없다고 실패한다(배치는 추론 파일만
    받는다).
    대신 캐시 API로 sentence-transformers의 표지 파일(`modules.json`)이 든 snapshot을 찾는다.
    """
    from huggingface_hub import try_to_load_from_cache

    cache_dir = str(models_dir(data_dir))
    for marker in ("modules.json", "config.json"):
        found = try_to_load_from_cache(model_name, marker, cache_dir=cache_dir)
        if isinstance(found, str):
            return Path(found).parent
    raise FileNotFoundError("model files are not in the local cache")


def make_embed_model(model_name: str, data_dir: str | Path, *, offline: bool):
    """`offline=True`면 허브에 묻지 않고 볼륨의 파일만 쓴다(대화 서비스). 파일이 없으면 예외다."""

    def build():
        if offline:
            os.environ["HF_HUB_OFFLINE"] = "1"
        from llama_index.embeddings.huggingface import HuggingFaceEmbedding

        return HuggingFaceEmbedding(
            model_name=model_name,
            cache_folder=str(models_dir(data_dir)),
            device="cpu",
            **_INSTRUCTIONS.get(model_name, {}),
        )

    # 102 사용자 기억 모델 생성과 겹치면 transformers가 프로세스 전역을 어긋나게 남긴다(#497)
    return load_serialized(build)
