"""Compose entry point. Keep the generated database credential outside the repository."""

import uvicorn
from .seed import seed


def main():
    seed()
    uvicorn.run("greencarbon.api.main:app", host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
