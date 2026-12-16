# Prime Kit consumer pilot

Dictionary lookup distinguishes configured text, explicit empty text, explicit null and absent keys. Prime Kit supplies only the mechanical lookup; locale/scope precedence, fallback, conflicts and tenant isolation remain Core contracts. Native array_key_exists is also sufficient; this pilot compares the named operation without requiring a wrapper in production.

This is a runnable PHP example, not the Core's selected implementation language, production dependency, normative API or release. Prime Kit is a development candidate pinned to `19e882e1a7e2c757ae38c90798793c0b8bdd5697`. No WordPress dependency. The Core may use native operations or a different realization when justified.

From this directory:

```sh
composer install --no-interaction
composer test
```

The assertions are executable and fail with a nonzero exit status. Independent verification and Prime Kit's licensing/acceptance are required before adopting it as a supported runtime dependency. Do not replace or bypass the Core's existing work order.
