<?php
declare(strict_types=1);

require __DIR__ . '/vendor/autoload.php';

use Period\PrimeKit\ArrayUtil;

// The Core must decide the resolution rules. Prime Kit only performs lookup.
// These are synthetic records, not a production dictionary or a resolver.
$labels = ['training' => 'Training', 'explicit_empty' => '', 'unconfigured' => null];
$missing = new stdClass();
$cases = [
    'configured' => [ArrayUtil::get($labels, 'training', $missing), 'Training'],
    'empty' => [ArrayUtil::get($labels, 'explicit_empty', $missing), ''],
    'null' => [ArrayUtil::get($labels, 'unconfigured', $missing), null],
    'missing' => [ArrayUtil::get($labels, 'unknown', $missing), $missing],
];
foreach ($cases as $name => [$actual, $expected]) {
    if ($actual !== $expected) {
        throw new RuntimeException('FAIL: ' . $name);
    }
    echo 'PASS: ', $name, PHP_EOL;
}
