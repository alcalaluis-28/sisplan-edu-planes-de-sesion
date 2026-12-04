"""Comprueba por HTTP la disponibilidad de Flask, MySQL y MongoDB."""

import argparse
import json
from urllib.error import URLError
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:5055')
    args = parser.parse_args()
    try:
        with urlopen(args.url.rstrip('/') + '/api/health', timeout=15) as response:
            if response.status != 200 or json.load(response) != {
                'status': 'OK', 'mysql': 'OK', 'mongodb': 'OK'
            }:
                raise RuntimeError('La API no confirmó la disponibilidad de ambas bases.')
    except (RuntimeError, URLError, ValueError, TimeoutError) as error:
        raise SystemExit(f'Comprobación fallida: {error}')
    print('Flask, MySQL y MongoDB disponibles.')


if __name__ == '__main__':
    main()
