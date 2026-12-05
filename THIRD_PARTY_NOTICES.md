# Third-party notices

## Douyin A-Bogus signing implementation

`src/encrypt/aBogus.py` adapts the bdms.js v1.0.1.19-fix.01 implementation from:

- JoeanAmier/TikTokDownloader, `src/encrypt/aBogus.py`, commit `0e81c3fdfc6fef6c1d5e93a15263382d08ed8a1c`:
  https://github.com/JoeanAmier/TikTokDownloader/blob/0e81c3fdfc6fef6c1d5e93a15263382d08ed8a1c/src/encrypt/aBogus.py
- Originally adapted by that project from Evil0ctal/Douyin_TikTok_Download_API, `src/dtk/signing/native/abogus.py`:
  https://github.com/Evil0ctal/Douyin_TikTok_Download_API

Portions Copyright (c) Evil0ctal.

The original implementation is licensed under the Apache License, Version 2.0.
A copy is included in [licenses/Apache-2.0](licenses/Apache-2.0).
The surrounding project retains its existing GPL-3.0 license.

Local modifications: retain the existing constructor and dictionary query interface;
use the existing gmssl dependency for SM3; derive stable browser geometry from the
configured platform; update SDK environment fields against a working Chrome 158
request captured on 2026-12-05; adapt formatting and variable names to this repository.
