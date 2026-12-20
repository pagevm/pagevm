# Katalog błędów (`pagevm/pagevm`)

| Kod | Objaw | Przyczyna | Rozwiązanie |
| --- | --- | --- | --- |
| `QuotaExceededError` | Instalacja Service Workera (`sw.js`) odrzucona | Brak wolnego miejsca w pamięci witryny (< 512 MiB lub próg dysku `< 10 GiB`) | Zwolnić miejsce na dysku i wyczyścić dane witryny, a następnie odświeżyć `/local/` |
| `PLS-HTTP-UNCOMPRESSED` | Wolne pierwsze pobranie WASM/JS (`> 180 s`) | Brak kompresji `gzip` dla `application/wasm` i `application/javascript` w dyrektywach nginx | Zastosować aktualny `plesk/nginx.conf` przez CoTutorial i zweryfikować `probe-http --require-encoding` |
