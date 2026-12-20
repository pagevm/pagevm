<?php
// Run on a freshly extracted release, before any benchmark rewrites its outputs.
declare(strict_types=1);
if (PHP_SAPI !== 'cli') {
    http_response_code(404);
    exit;
}
if (PHP_VERSION_ID < 80100) {
    fwrite(STDERR, "Potrzebujesz PHP CLI w wersji 8.1 lub nowszej.\n");
    exit(2);
}
if ($argc > 2 || ($argc === 2 && $argv[1] !== '--all')) {
    fwrite(STDERR, "php bin/verify.php [--all]\n");
    exit(2);
}
$all = $argc === 2;
$base = dirname(__DIR__, 2);
$public = 'plesk/httpdocs/';
$site = $public.'local/';
function demand(bool $test, string $reason): void {
    if (!$test) {
        throw new RuntimeException($reason);
    }
}
function checkFile(string $path, string $digest): void {
    global $base;
    $name = $base.'/'.$path;
    demand(is_file($name) && !is_link($name) && is_readable($name) && realpath($name) === $name,
        "Brak pliku lub niedozwolone dowiązanie $path");
    demand(hash_file('sha256', $name) === $digest, "Zmieniony plik $path");
}
try {
    demand(is_file($base.'/SHA256SUMS') && !is_link($base.'/SHA256SUMS'),
        'Brak SHA256SUMS. Rozpakuj całe wydanie do nowego folderu.');
    $rows = file($base.'/SHA256SUMS', FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
    demand($rows !== false, 'Nie można odczytać SHA256SUMS.');
    $manifest = [];
    $count = 0;
    foreach ($rows as $line) {
        demand(preg_match('~^([a-f0-9]{64})  ([^/\\\\:\x00-\x1f][^\\\\:\x00-\x1f]*)$~D', $line, $parts) === 1,
            'Nieprawidłowy wiersz SHA256SUMS.');
        $key = $parts[2];
        demand(!isset($manifest[$key]) && !preg_match('~(?:^|/)\.{1,2}(?:/|$)|//~', $key),
            'Niedozwolona lub powtórzona ścieżka w SHA256SUMS.');
        $manifest[$key] = $parts[1];
        if ($all || str_starts_with($key, 'plesk/') || $key === 'bin/verify.php') {
            checkFile($key, $parts[1]);
            $count++;
        }
    }
    foreach (['bin/verify.php','plesk/bin/verify.php','plesk/bin/router.php','plesk/nginx.conf',
              $public.'index.php', $public.'.htaccess'] as $required) {
        demand(isset($manifest[$required]), "Wydanie nie zawiera $required");
    }
    $required = ['index.html','app.css','app.js','uno.js','sw.js','assets.json','notices.txt',
        'manifest.webmanifest','mark.svg','route.onnx','route.json','router.mjs','route-ui.mjs',
        'autonomy.mjs','session.mjs','speech.mjs','grammar.json','VOICE-NOTICES.txt',
        'demo-office.wav','demo-audit.wav','demo-mixed.wav','demo-deny.wav','demo-total.wav',
        'ORT-LICENSE.txt','ORT-NOTICES.txt','ort.wasm.min.mjs','ort-wasm-simd-threaded.wasm','ort-wasm-simd-threaded.mjs'];
    foreach ($required as $file) {
        demand(isset($manifest[$site.$file]) && filesize($base.'/'.$site.$file) > 0, "Brak składnika strony $file");
    }
    $model = json_decode(file_get_contents($base.'/'.$site.'route.json'), true, 16, JSON_THROW_ON_ERROR);
    demand(($model['sha256'] ?? '') === $manifest[$site.'route.onnx'], 'Model ONNX i jego słownik należą do różnych wersji.');
    demand(file_get_contents($base.'/'.$site.'ort-wasm-simd-threaded.wasm', false, null, 0, 4) === "\0asm",
        'Nieprawidłowy nagłówek ONNX Runtime.');
    $vendor = $site.'vendor/';
    $vendored = [];
    // A speech-only vendor/ tree is valid for an optional CDN office setup.
    $voice = [
        'vosk.js'=>'29504515526e974f4cb053cf08811c4de5fb2a74007c0a5a957db50eaa8d5d0c',
        'pl-0.22.tar.gz'=>'a958ed91c8aed2086300a9706ae5d2f9746d1329f5b84119217369301e7dc6fc',
    ];
    $worker = file_get_contents($base.'/'.$site.'sw.js');
    foreach ($voice as $file=>$digest) {
        demand(($manifest[$vendor.$file] ?? '') === $digest, "Błędna wersja Vosk $file");
        demand(str_contains($worker, 'sha256-'.base64_encode(hex2bin($digest))), "Nieaktualny skrót Vosk w sw.js dla $file");
        $vendored[$vendor.$file] = true;
    }
    $grammar = json_decode(file_get_contents($base.'/'.$site.'grammar.json'), true, 16, JSON_THROW_ON_ERROR);
    demand(!empty($grammar['phrases']) && is_array($grammar['phrases']) && !empty($grammar['reject']) &&
        is_array($grammar['reject']) && is_array($grammar['dsl'] ?? null), 'Niekompletna gramatyka komend.');
    foreach ($grammar['phrases'] as $phrase=>$command) {
        demand(is_string($command) && trim($command) !== '' && !empty($grammar['dsl'][$phrase]) &&
               is_array($grammar['dsl'][$phrase]) && !in_array($phrase, $grammar['reject'], true),
               'Niezgodność słownika i planu komendy.');
    }
    foreach (['office','total','audit','deny','mixed'] as $demo) {
        $hdr = file_get_contents($base.'/'.$site."demo-$demo.wav", false, null, 0, 12);
        demand(substr($hdr,0,4)==='RIFF' && substr($hdr,8,4)==='WAVE', "Nieprawidłowy plik WAV $demo");
    }
    $entries = json_decode(file_get_contents($base.'/'.$site.'assets.json'), true, 16, JSON_THROW_ON_ERROR);
    $names = ['soffice.js','soffice.data.js.metadata','soffice.data','soffice.wasm','zeta.js'];
    $mirror = false;
    foreach (array_merge($names,['ready.json']) as $file) {
        if (file_exists($base.'/'.$vendor.$file)) $mirror = true;
    }
    demand(is_array($entries) && count($entries) === count($names), 'Niekompletny manifest silnika.');
    foreach ($entries as $entry) {
        $file = $entry['name'] ?? '';
        demand(in_array($file, $names, true) && !isset($vendored[$vendor.$file]) &&
            preg_match('/^[a-f0-9]{64}$/D', $entry['sha256'] ?? '') === 1 &&
            is_int($entry['bytes'] ?? null) && $entry['bytes'] > 0, 'Niepoprawny manifest silnika.');
        $vendored[$vendor.$file] = true;
        if ($mirror) {
            demand(($manifest[$vendor.$file] ?? '') === $entry['sha256'], "Błędny skrót w manifeście dla $file");
            demand(filesize($base.'/'.$vendor.$file) === $entry['bytes'], "Niezgodny rozmiar $file");
        }
    }
    if ($mirror) {
        $marker = $vendor.'ready.json';
        demand(isset($manifest[$marker]) && is_file($base.'/'.$marker) && !is_link($base.'/'.$marker), 'Niekompletny lokalny silnik.');
        $ready = json_decode(file_get_contents($base.'/'.$marker), true, 8, JSON_THROW_ON_ERROR);
        demand(($ready['sha256'] ?? '') === $entries[0]['sha256'], 'Nieaktualna wersja silnika.');
        $vendored[$marker] = true;
    }
    // Fail on every untracked object in the public tree, including obsolete executable code.
    $walk = new RecursiveDirectoryIterator($base.'/'.$public, FilesystemIterator::SKIP_DOTS);
    foreach (new RecursiveIteratorIterator($walk, RecursiveIteratorIterator::SELF_FIRST) as $item) {
        $key = substr($item->getPathname(), strlen($base)+1);
        demand(!$item->isLink(), "Dowiązanie w katalogu strony $key");
        if ($item->isDir()) {
            demand(in_array($key.'/', [$site,$vendor], true), "Obcy katalog $key");
        } else {
            demand($item->isFile() && (isset($manifest[$key]) || isset($vendored[$key])) &&
                (in_array($key, [$public.'index.php', $public.'.htaccess'], true) || isset($vendored[$key]) ||
                (preg_match('~^plesk/httpdocs/local/[A-Za-z0-9_-][A-Za-z0-9._-]*\.(?:js|css|html|txt|svg|json|webmanifest|onnx|mjs|wasm|wav)$~D', $key)
                 && !preg_match('~\.(?:php[0-9]*|phtml|phar)\.~i', $key))),
                "Plik spoza listy publicznej $key");
        }
    }
    $mode = $mirror ? 'lokalna kopia silnika' : 'silnik pobierany przy pierwszym użyciu';
    echo "OK • SHA-256 • $count plików • Vosk PL • $mode\n";
    echo "Katalog domeny  $base/plesk/httpdocs\n";
    echo "Start lokalny  php -S 127.0.0.1:8080 -t plesk/httpdocs plesk/bin/router.php\n";
} catch (Throwable $e) {
    fwrite(STDERR, "Błąd kontroli. ".$e->getMessage()."\n");
    exit(1);
}
