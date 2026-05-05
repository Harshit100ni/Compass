import argparse
import asyncio
import sys
from pathlib import Path

from app.core import configure_logging, get_settings
from app.ingest.pipeline import ingest_documents


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest Markdown documents into Weaviate.")
    parser.add_argument(
        "data_dir",
        type=Path,
        help="Directory containing .md files to ingest.",
    )
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(level=settings.log_level)

    asyncio.run(ingest_documents(args.data_dir, settings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
