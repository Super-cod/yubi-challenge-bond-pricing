"""Module entry point for `python -m bondpx`."""


def main() -> None:
    from bondpx.cli import app

    app()


if __name__ == "__main__":
    main()
