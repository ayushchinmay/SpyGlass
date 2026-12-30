import { useState } from 'react'
import { ScrollText } from 'lucide-react'
import { standalone } from './api'
import { Drawer } from './ui'

export function LicenseDetails() {
  const [open, setOpen] = useState(false)
  return <>
    <button type="button" className="text-btn" onClick={() => setOpen(true)}>
      <ScrollText />Licenses &amp; credits
    </button>
    {open && <Drawer title="Licenses & credits" icon={ScrollText} close={() => setOpen(false)}>
      <section className="form-block">
        <h3>Application and data</h3>
        <p>The SpyGlass source code is MIT. The bundled SG-2.3 detector and the optional MAA1 family classifier carry separate CC BY-NC 4.0 noncommercial terms. Keep the relevant credits and modification notices.</p>
        <p>SpyGlass contributors trained MAA1 on MAABench by Minseok Ko, Hyunseok Lee, Woomin Song, Beomjun Kim, Jinwoo Shin and Kunwoong Kim (KAIST). The 2.63 MB model is a separate, opt-in download.</p>
        {import.meta.env.PROD && <nav aria-label="Licenses" className="license-links">
          {standalone && <a href="./LICENSE.txt" target="_blank" rel="noopener noreferrer">Application license</a>}
          <a href="./THIRD_PARTY_NOTICES.txt" target="_blank" rel="noopener noreferrer">Dashboard licenses and font notices</a>
          {standalone && <>
            <a href="./dictionary/NOTICES.txt" target="_blank" rel="noopener noreferrer">Dictionary notices</a>
            <a href="./model/NOTICE.txt" target="_blank" rel="noopener noreferrer">Model attribution</a>
            <a href="./optional-models/MODEL_LICENSE.txt" target="_blank" rel="noopener noreferrer">MAA1 credits</a>
          </>}
        </nav>}
      </section>
      <section className="form-block">
        <h3>SG-3.0 · Non-Commercial Research</h3>
        <p>The paired-edit model uses Microsoft DeBERTa-v3-xsmall (MIT). Its experimental weights are separate from the application. SpyGlass designates them CC BY-NC 4.0, subject to upstream terms. Release is on hold for review.</p>
        <p>Training sources include GRADTEX, BEEMO, No Robots, Re3, OpenAssistant, SciDet, Ghostbuster, UltraFeedback, MAABench and local Qwen3.5-4B drafts. Some sources omit authors or original prompts. Missing identities limit checks for training and test overlap.</p>
        <p>Human false alerts are measured over eligible human passages, including inconclusive verdicts, with short or unsupported inputs excluded. The Guide explains the separate overall measure.</p>
        <nav className="license-links" aria-label="Research credits">
          <a href="./model/SG3-RESEARCH.txt" target="_blank" rel="noopener noreferrer">Training sources and terms</a>
        </nav>
      </section>
      <section className="form-block">
        <h3>Optional local tools</h3>
        <p>The optional <a href="https://huggingface.co/Deckard618/textdet" target="_blank" rel="noreferrer">Deckard618 Ettin 68M classifier</a> uses an Ettin encoder from Johns Hopkins University Center for Language and Speech Processing (2025). <a href="https://huggingface.co/Deckard618/textdet/blob/8b677e1bd3bc6421ae710352cda13ca65502147b/ettin-68m/LICENSE-ettin-68m.txt" target="_blank" rel="noreferrer">MIT license</a>. Weights download separately from Hugging Face.</p>
        <p>Desklib DeBERTa and its separate ONNX conversion declare MIT. Local rewrite models come from your own Ollama or llama.cpp server. Check the terms of each installed model. The earlier browser rewrite conversion was removed because it lacked a separate license declaration.</p>
      </section>
    </Drawer>}
  </>
}
