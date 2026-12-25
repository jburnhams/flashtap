# Artwork a template waits for

A template names what it wants before it exists, anywhere it would name a picture:

| Name | Needs in `extensions.assets` |
|---|---|
| `picture:tadpole` | nothing: the name says it |
| `diagram:water-cycle`, `scene:farm-yard` | a `description` and at least one of `requirements` |

```json
"extensions": {"assets": {"diagram:water-cycle": {"description": "The water cycle.", "requirements": ["an arrow for each change"]}}}
```

1. **Spec.** It saves as a draft; the name stands in for the artwork.
2. **Request.** `flashtap templates assets` lists what is missing; `--request` asks strata-etch for it (`--etch` or `FLASHTAP_ETCH_URL`).
3. **Draft.** Once strata-etch has it approved, review the template with it.
4. **Trial and live.** Publishing is refused while anything it names is missing.

Flashtap copies no artwork: it asks strata-etch whether each is there (`flashtap.artwork`) and the browser fetches it from strata-etch.
