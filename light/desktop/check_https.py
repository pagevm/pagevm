"""Small HTTPS preflight through the desktop's private CONNECT gateway."""
import http.client
import json
import ssl
import sys
import time

SITES = [('www.debian.org', b'Debian'), ('example.org', b'Example Domain')]


def check(host, expected):
    result = {'host':host, 'ok':False}
    start = time.monotonic()
    conn = http.client.HTTPSConnection('gateway', 3128, timeout=30,
                                       context=ssl.create_default_context())
    try:
        # Python 3.11 may send HTTP/1.0 via set_tunnel. The runtime
        # (Debian 13, Python 3.13) supplies an HTTP/1.1 CONNECT and Host.
        conn.set_tunnel(host, 443)
        conn.request('GET', '/', headers={'Host':host, 'Accept-Encoding':'identity',
                                          'User-Agent':'PageVM-HTTPS-Check/0.17',
                                          'Connection':'close'})
        response = conn.getresponse()
        result.update(status=response.status, tls_verified=True)
        result['ok'] = response.status==200 and expected in response.read(196608)
    except ssl.SSLCertVerificationError:
        result['error']='tls_certificate'
    except (TimeoutError,ConnectionRefusedError) as err:
        result['error']=type(err).__name__
    except (OSError,http.client.HTTPException) as err:
        result['error']='gateway_or_network' if isinstance(err,OSError) else 'http'
    finally:
        conn.close()
    result['seconds'] = round(time.monotonic()-start,3)
    return result


if __name__ == '__main__':
    rows=[check(*site) for site in SITES]
    ok=all(row['ok'] for row in rows)
    print(json.dumps({'ok':ok, 'sites':rows},sort_keys=True))
    sys.exit(0 if ok else 1)
