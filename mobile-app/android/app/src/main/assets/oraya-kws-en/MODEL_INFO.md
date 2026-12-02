# Oraya local wake phrase model

- Engine/runtime: sherpa-onnx Android Java/Kotlin runtime `1.13.5` (Apache-2.0).
- Model: `sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01`, English Zipformer transducer, int8 encoder/joiner, CPU provider, one inference thread.
- Wake keyword: `Hey Oraya`, represented using the model's BPE tokens in `keywords.txt`; keyword threshold `0.10`.
- Model files are bundled in this Android app under this directory. Runtime copies them to app-private files on first use. Total bundled model/tokenizer/keyword payload is about 6.3 MB.
- Runtime: Apache-2.0. The upstream maintainer pointed to the official ModelScope model card, which is marked Apache 2.0; a copy of the model README is also reported to identify Apache 2.0. See <https://github.com/k2-fsa/sherpa-onnx>, <https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html>, and <https://www.modelscope.cn/models/pkufool/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01/summary>.
- The training data is GigaSpeech XL. Upstream discussion distinguishes the model-card license from GigaSpeech data terms and notes that derived-model commercial use may depend on fair-use/copyright conditions. The prototype bundles this model for local project testing; this is not legal clearance for commercial redistribution. Recheck the current model card and dataset terms before publicly distributing a commercial app.
- The model performs local keyword inference. Oraya does not save or send wake-listening PCM. The following one-shot command recognizer is Android's speech recognition service and may require network access; it is not an offline guarantee.
- Wake phrase recognition is English-only. After the wake, command speech recognition uses Oraya's selected English or French locale. The phrase itself is not localized.
- This is an integration test model selection, not a validated production false-activation/false-rejection model. Real rooms, accents, microphones and noise levels still need physical evaluation.

The included artifacts use these SHA-256 checksums:

| File | SHA-256 |
| --- | --- |
| `bpe.model` | `C8A2A0129C4AB8E463164C142F82D25649661B122C8CD0B7AAB5C9E80B90AD24` |
| `decoder-epoch-12-avg-2-chunk-16-left-64.onnx` | `F61EBD3EED3773A44D088D53DFAE92DBB6AEC4839F4DCAEE2D402414741663A3` |
| `encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx` | `1E721676515BCD42A186979733981213C66C80DB680E1CC582DFEDF3BE76E678` |
| `joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx` | `EAE9DA0C7E1E6C6A3F4CC42D167899C388F6C6701B94CB96320E4F55DF79624C` |
| `keywords.txt` | `1C4FAC5A859D405914278E1D4D270E5D005CD41F8BC7693BC249C0A868FFD568` |
| `tokens.txt` | `FD2DED4050A55D2B1578870BA8697D02371980217806B7558BD0A5CC60F3BA53` |
