# Model providers
A provider is a factory `(name, **options) -> generator`; a generator is `(prompt) -> str` where `prompt` has `system`, `user`, `schema` (a JSON schema it may enforce) and `attempt` (add it to a fixed seed so retries differ).

```python
import tracescript

@tracescript.register("mine")
def mine(name, **options):
    return lambda prompt: call_my_server(name, prompt["system"], prompt["user"])   # must return JSON text
```
To ship it as a package:
```toml
[project.entry-points."tracescript.providers"]
mine = "my_package:mine"
```
