<?php
// Restricted loopback development server. Never include a path from the request.
declare(strict_types=1);
if (PHP_SAPI !== 'cli-server') {
    http_response_code(404);
    exit;
}
$root = dirname(__DIR__).'/httpdocs';
$host = $_SERVER['HTTP_HOST'] ?? '';
$expected = '127.0.0.1:'.$_SERVER['SERVER_PORT'];
if ($host !== $expected) {
    http_response_code(403);
    exit;
}
header_remove('X-Powered-By');
header('Cross-Origin-Opener-Policy: same-origin');
header('Cross-Origin-Embedder-Policy: require-corp');
header('Cross-Origin-Resource-Policy: same-origin');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
header('Referrer-Policy: no-referrer');
header('Cache-Control: no-cache');
$method = $_SERVER['REQUEST_METHOD'];
if (!in_array($method, ['GET','HEAD'], true)) {
    header('Allow: GET, HEAD');
    http_response_code(405);
    exit;
}
$path = explode('?', $_SERVER['REQUEST_URI'], 2)[0];
if (in_array($path, ['/', '/index.php'], true)) {
    require $root.'/index.php';
}
if ($path === '/local') {
    header('Location: /local/', true, 308);
    exit;
}
if ($path === '/local/') {
    $path .= 'index.html';
}
if (!preg_match('~^/local/(?:[A-Za-z0-9_-][A-Za-z0-9._-]*\.(?:js|css|html|txt|svg|json|webmanifest|onnx|mjs|wasm|wav)|vendor/(?:ready\.json|soffice\.(?:js|wasm|data|data\.js\.metadata)|zeta\.js|vosk\.js|pl-0\.22\.tar\.gz))$~D', $path)
    || preg_match('~\.(?:php[0-9]*|phtml|phar)\.~i', $path)
    || realpath($root.$path) !== realpath($root).$path || !is_file($root.$path)) {
    http_response_code(404);
    exit;
}
$types = [
    'html'=>'text/html; charset=utf-8', 'css'=>'text/css; charset=utf-8',
    'js'=>'application/javascript', 'mjs'=>'application/javascript',
    'json'=>'application/json', 'metadata'=>'application/json',
    'webmanifest'=>'application/manifest+json', 'txt'=>'text/plain; charset=utf-8',
    'svg'=>'image/svg+xml', 'wasm'=>'application/wasm', 'onnx'=>'application/octet-stream',
    'data'=>'application/octet-stream','wav'=>'audio/wav','gz'=>'application/gzip'
];
header('Content-Type: '.$types[pathinfo($path, PATHINFO_EXTENSION)]);
header('Content-Length: '.filesize($root.$path));
if ($method === 'GET') {
    readfile($root.$path);
}
exit;
