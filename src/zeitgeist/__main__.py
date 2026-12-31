import argparse
import sys

from .app import create_app
from .config import ConfigError, load_config


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="zeitgeist")
    parser.add_argument("-c", "--config", default="config.yaml")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
    except ConfigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    app = create_app(config)
    print(f"zeitgeist running at http://{config.host}:{config.port}")
    app.run(host=config.host, port=config.port, threaded=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
