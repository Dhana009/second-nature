# Code copied from plugboard (MIT)

**For:** anyone checking the licences of the code in this plugin
**What:** two files hold code copied as it is from [plugboard](https://github.com/Dhana009/plugboard), which is built on
[claude-mods](https://github.com/Plagemes/claude-mods) by Plagemes and contributors. That code is under the MIT licence
below.

| File | What was copied |
|---|---|
| `hooks/register.ts` | The region between `#region @vendored shared/hub-client.ts` and its `#endregion` (the hub client) |
| `types/mods-hub.d.ts` | The whole file (the hub's contract) |

Each copy carries plugboard's marker line with the source's hash; when plugboard changes these files, copy them again
from a plugboard checkout (plugboard's `docs/PLUG_IN.md`, step 2).

```
MIT License

Copyright (c) 2026 Plagemes (claude-mods, the original work)
Copyright (c) 2026 Dhana009 (plugboard changes and additions)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```