import { useState, useRef, useEffect, useCallback } from 'react'
import { humanizeText, humanizeChunked, uploadFile, exportPdf, warmupModel } from './api'

import heroMain from './assets/illustrations/hero-main.png'
import doodleIcons from './assets/illustrations/doodle-icons.png'
import uploadIllustration from './assets/illustrations/upload-illustration.png'
import aiHumanization from './assets/illustrations/ai-humanization.png'
import loadingAnimation from './assets/illustrations/loading-animation.png'
import emptyState from './assets/illustrations/empty-state.png'
import pencilMascot from './assets/illustrations/pencil-mascot.png'

const TONES = ['professional', 'casual', 'academic', 'friendly']
const STRENGTHS = ['light', 'medium', 'aggressive']
const PASSES = [1, 2, 3]
const MAX_CHARS = 50000
const CHUNK_THRESHOLD = 1200
const ACCEPTED_TYPES = '.pdf,.docx,.png,.jpg,.jpeg'
const MAX_FILE_SIZE = 10 * 1024 * 1024

const MODELS = [
  {
    value: 'gemma2:2b',
    label: 'Fast (gemma2:2b)',
    hint: 'Resumes, assignments',
    speed: 'Fast',
    latency: '3–10s',
    hardware: 'Recommended for most laptops',
    useCase: 'Best for resumes and assignments',
  },
  {
    value: 'gemma2:9b',
    label: 'Balanced (gemma2:9b)',
    hint: 'Research, reports',
    speed: 'Moderate',
    latency: '15–60s on CPU',
    hardware: 'Better academic tone',
    useCase: 'Recommended for research papers',
  },
  {
    value: 'qwen3:8b',
    label: 'Experimental (qwen3:8b)',
    hint: 'Analytical rewriting',
    speed: 'Slow on CPU',
    latency: '20–90s',
    hardware: 'May be slower on CPU-only systems',
    useCase: 'Analytical rewriting',
  },
]

const charLimitWarning = 5000

function App() {
  const [text, setText] = useState('')
  const [tone, setTone] = useState('professional')
  const [strength, setStrength] = useState('medium')
  const [passes, setPasses] = useState(1)
  const [modelName, setModelName] = useState('gemma2:2b')
  const [output, setOutput] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)
  const [pdfExporting, setPdfExporting] = useState(false)
  const [rewriteMeta, setRewriteMeta] = useState(null)

  // Upload state
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const [extractedText, setExtractedText] = useState('')
  const [uploadedFile, setUploadedFile] = useState('')
  const [dragOver, setDragOver] = useState(false)
  const [isOcr, setIsOcr] = useState(false)
  const fileInputRef = useRef(null)
  const appSectionRef = useRef(null)
  const featuresRef = useRef(null)
  const modelsRef = useRef(null)
  const howItWorksRef = useRef(null)
  const helpRef = useRef(null)

  const [activeSection, setActiveSection] = useState('')
  const [openFaq, setOpenFaq] = useState(null)

  const scrollTo = useCallback((ref) => {
    ref.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [])

  const scrollToApp = useCallback(() => {
    appSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [])

  // Chunking progress
  const [progress, setProgress] = useState({ active: false, current: 0, total: 0 })

  // Elapsed time counter for long operations
  const [elapsed, setElapsed] = useState(0)
  const elapsedRef = useRef(null)

  useEffect(() => {
    if (loading) {
      setElapsed(0)
      elapsedRef.current = setInterval(() => {
        setElapsed(prev => prev + 1)
      }, 1000)
    } else {
      if (elapsedRef.current) {
        clearInterval(elapsedRef.current)
        elapsedRef.current = null
      }
    }
    return () => {
      if (elapsedRef.current) {
        clearInterval(elapsedRef.current)
      }
    }
  }, [loading])

  // Warmup state
  const [warmingUp, setWarmingUp] = useState(false)
  const [warmupStatus, setWarmupStatus] = useState('')

  const charCount = text.length

  // ── Upload handlers ────────────────────────────────────────────────────

  const handleFile = async (file) => {
    if (!file) return

    setUploadError('')
    setExtractedText('')
    setUploadedFile('')
    setIsOcr(false)

    if (!file.name.match(/\.(pdf|docx|png|jpg|jpeg)$/i)) {
      setUploadError('Only PDF, DOCX, and image files are supported.')
      return
    }

    if (file.size > MAX_FILE_SIZE) {
      setUploadError(`File too large (${(file.size / 1024 / 1024).toFixed(1)} MB). Max: 10 MB.`)
      return
    }

    setUploading(true)
    setUploadedFile(file.name)

    try {
      const result = await uploadFile(file)
      setExtractedText(result.text)
      setIsOcr(Boolean(file.name.match(/\.(png|jpg|jpeg)$/i)))
    } catch (err) {
      setUploadError(err.message || 'Failed to extract text from file.')
      setUploadedFile('')
    } finally {
      setUploading(false)
    }
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setDragOver(false)
    const file = e.dataTransfer.files[0]
    handleFile(file)
  }

  const handleDragOver = (e) => {
    e.preventDefault()
    setDragOver(true)
  }

  const handleDragLeave = () => {
    setDragOver(false)
  }

  const handleFileSelect = (e) => {
    const file = e.target.files[0]
    handleFile(file)
    e.target.value = ''
  }

  const useExtractedText = () => {
    setText(extractedText)
    setExtractedText('')
    setUploadedFile('')
  }

  // ── Humanize handlers ──────────────────────────────────────────────────

  const handleHumanize = async () => {
    if (!text.trim()) return

    setLoading(true)
    setError('')
    setOutput('')
    setCopied(false)
    setProgress({ active: false, current: 0, total: 0 })

    const useChunked = charCount > CHUNK_THRESHOLD || passes > 1

    try {
      let result

      if (useChunked) {
        result = await humanizeChunked(
          text, tone, strength, passes, modelName,
          (current, total) => setProgress({ active: true, current, total }),
        )
      } else {
        result = await humanizeText(text, tone, strength, modelName)
      }

      setOutput(result.humanized_text)
      setRewriteMeta({
        model_used: modelName,
        tone,
        strength,
        passes,
        latency_ms: result.latency_ms || 0,
        chunks_total: result.chunks_total || 1,
        char_count: charCount,
      })
    } catch (err) {
      setError(err.message || 'Something went wrong. Is the backend running?')
    } finally {
      setLoading(false)
      setProgress({ active: false, current: 0, total: 0 })
    }
  }

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(output)
    } catch {
      const ta = document.createElement('textarea')
      ta.value = output
      document.body.appendChild(ta)
      ta.select()
      document.execCommand('copy')
      document.body.removeChild(ta)
    }
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const handlePdfDownload = async () => {
    if (!output) return
    setPdfExporting(true)
    try {
      await exportPdf(output, 'Humanized Text', rewriteMeta || {})
    } catch (err) {
      setError(err.message || 'Failed to export PDF.')
    } finally {
      setPdfExporting(false)
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      handleHumanize()
    }
  }

  const handleWarmup = async () => {
    setWarmingUp(true)
    setWarmupStatus('')
    try {
      const result = await warmupModel(modelName)
      setWarmupStatus(`Warmup complete (${result.latency_ms}ms)`)
      setTimeout(() => setWarmupStatus(''), 4000)
    } catch (err) {
      setWarmupStatus(err.message || 'Warmup failed')
      setTimeout(() => setWarmupStatus(''), 6000)
    } finally {
      setWarmingUp(false)
    }
  }

  // ── Scroll spy — highlights active nav section ─────────────────────────
  useEffect(() => {
    const refs = [
      { key: 'Features', ref: featuresRef },
      { key: 'Models', ref: modelsRef },
      { key: 'How It Works', ref: howItWorksRef },
      { key: 'Help', ref: helpRef },
    ]
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            const found = refs.find((r) => r.ref.current === entry.target)
            if (found) setActiveSection(found.key)
          }
        }
      },
      { rootMargin: '-40% 0px -55% 0px', threshold: 0 },
    )
    for (const { ref } of refs) {
      if (ref.current) observer.observe(ref.current)
    }
    return () => observer.disconnect()
  }, [])

  const selectedModel = MODELS.find((m) => m.value === modelName)

  // ── Render ─────────────────────────────────────────────────────────────

  const navItems = [
    { label: 'Features', ref: featuresRef },
    { label: 'Models', ref: modelsRef },
    { label: 'How It Works', ref: howItWorksRef },
    { label: 'Help', ref: helpRef },
  ]

  return (
    <div className="min-h-screen bg-[radial-gradient(#e8dcc8_0.8px,transparent_0.8px)] [background-size:24px_24px] from-stone-50 via-amber-50 to-orange-50">
      {/* ── Navigation Bar ─────────────────────────────────────────────── */}
      <nav className="sticky top-0 z-50 mx-auto flex max-w-6xl items-center justify-between bg-[radial-gradient(#e8dcc8_0.8px,transparent_0.8px)]/95 px-6 pt-6 pb-4 backdrop-blur-sm md:px-8 md:pt-8">
        <button onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })} className="bg-gradient-to-r from-rose-900 to-amber-800 bg-clip-text text-lg font-bold tracking-tight text-transparent">
          VijayaMuchata
        </button>
        <div className="flex items-center gap-1 md:gap-4">
          {navItems.map(({ label, ref }) => (
            <button
              key={label}
              onClick={() => scrollTo(ref)}
              className={`relative rounded-full px-3 py-1.5 text-sm font-medium transition-all duration-200 md:px-4 md:py-2 ${
                activeSection === label
                  ? 'bg-rose-100 text-rose-900 shadow-inner'
                  : 'text-stone-600 hover:bg-rose-50 hover:text-rose-800'
              }`}
            >
              {label}
              {activeSection === label && (
                <span className="absolute -bottom-0.5 left-1/2 h-0.5 w-4 -translate-x-1/2 rounded-full bg-rose-400" />
              )}
            </button>
          ))}
          <button
            onClick={scrollToApp}
            className="rounded-full bg-rose-800 px-4 py-1.5 text-sm font-semibold text-white shadow-md shadow-rose-200 transition-all duration-200 hover:bg-rose-700 hover:shadow-lg hover:shadow-rose-300 active:scale-95 md:px-5 md:py-2"
          >
            Try Now
          </button>
        </div>
      </nav>

      {/* ── Hero Section ────────────────────────────────────────────────── */}
      <section className="mx-auto max-w-6xl px-6 pb-20 pt-4 md:px-8 md:pb-28 md:pt-8">
        <div className="flex flex-col items-center gap-10 md:flex-row md:gap-16">
          {/* Left: text + CTA */}
          <div className="flex-1 space-y-7">
            <div className="inline-flex items-center gap-2 rounded-full bg-rose-50 px-4 py-1.5 text-xs font-medium text-rose-700">
              <span className="inline-block h-2 w-2 rounded-full bg-rose-400" />
              Local &amp; Private
            </div>
            <h1 className="text-4xl font-bold leading-[1.15] tracking-tight text-stone-800 md:text-5xl md:leading-[1.1]">
              Make AI Writing
              <br />
              <span className="bg-gradient-to-r from-rose-800 to-amber-700 bg-clip-text text-transparent">
                Feel Human Again
              </span>
            </h1>
            <p className="max-w-lg text-base leading-relaxed text-stone-600 md:text-lg">
              Rewrite essays, resumes, reports, and research writing
              into natural human expression — locally and privately.
            </p>
            <div className="flex items-center gap-4">
              <button
                onClick={scrollToApp}
                className="rounded-xl bg-gradient-to-b from-rose-800 to-rose-900 px-8 py-3.5 text-sm font-semibold text-white shadow-lg shadow-rose-200 transition-all duration-200 hover:from-rose-700 hover:to-rose-800 hover:shadow-xl hover:shadow-rose-300 active:scale-[0.97]"
              >
                Try Now
              </button>
              <span className="text-xs text-stone-400">
                No sign-up &middot; Runs locally
              </span>
            </div>
          </div>

          {/* Right: hero illustration */}
          <div className="flex-1 md:block">
            <img
              src={heroMain}
              alt="Student creative workspace with notebook and doodle decorations"
              className="h-auto w-full drop-shadow-xl"
            />
          </div>
        </div>
      </section>

      {/* ── Features Section ───────────────────────────────────────────── */}
      <section ref={featuresRef} className="mx-auto max-w-6xl px-6 pb-16 md:px-8 md:pb-24">
        <div className="mb-10 text-center">
          <span className="inline-flex items-center gap-2 rounded-full bg-rose-50 px-4 py-1.5 text-xs font-medium text-rose-700">
            <span className="inline-block h-2 w-2 rounded-full bg-rose-400" />
            Features
          </span>
          <h2 className="mt-4 text-3xl font-bold text-stone-800 md:text-4xl">Everything You Need</h2>
          <p className="mx-auto mt-2 max-w-lg text-stone-500">Local AI rewriting, document support, and export — all in one cozy workspace.</p>
        </div>
        <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
          {[
            { title: 'Local AI Processing', desc: 'Runs entirely on your machine. No data leaves your computer. No cloud costs.', icon: '🧠' },
            { title: 'AI Detection Reduction', desc: 'Multi-pass rewriting engine that removes robotic phrasing and AI fingerprints.', icon: '🎭' },
            { title: 'PDF Export Reports', desc: 'Generate professional PDFs with rewrite metadata, analytics scoring, and branding.', icon: '📄' },
            { title: 'Multi-Model Rewriting', desc: 'Choose from Fast, Balanced, or Experimental models to match your hardware.', icon: '⚡' },
          ].map(({ title, desc, icon }) => (
            <div key={title} className="group rounded-xl border border-stone-200 bg-white/70 p-6 shadow-sm transition-all duration-200 hover:-translate-y-1 hover:border-rose-200 hover:shadow-lg">
              <div className="mb-3 flex items-center gap-3">
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-rose-50 text-lg transition-all duration-200 group-hover:bg-rose-100">{icon}</span>
                <h3 className="text-sm font-bold text-stone-800">{title}</h3>
              </div>
              <p className="text-sm leading-relaxed text-stone-500">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ── Models Section ──────────────────────────────────────────────── */}
      <section ref={modelsRef} className="mx-auto max-w-6xl px-6 pb-16 md:px-8 md:pb-24">
        <div className="mb-10 text-center">
          <span className="inline-flex items-center gap-2 rounded-full bg-rose-50 px-4 py-1.5 text-xs font-medium text-rose-700">
            <span className="inline-block h-2 w-2 rounded-full bg-rose-400" />
            Models
          </span>
          <h2 className="mt-4 text-3xl font-bold text-stone-800 md:text-4xl">Choose Your Rewrite Engine</h2>
          <p className="mx-auto mt-2 max-w-lg text-stone-500">Pick the model that matches your hardware and quality needs.</p>
        </div>
        <div className="grid gap-6 md:grid-cols-3">
          {[
            { name: 'gemma2:2b', badge: 'Fast', speed: '3–10s', quality: 'Good', hardware: 'Most laptops', use: 'Resumes, assignments', color: 'border-emerald-200 bg-emerald-50/50', badgeColor: 'bg-emerald-100 text-emerald-700' },
            { name: 'gemma2:9b', badge: 'Balanced', speed: '15–60s', quality: 'Better', hardware: '16 GB+ / Apple Silicon', use: 'Research papers, reports', color: 'border-amber-200 bg-amber-50/50', badgeColor: 'bg-amber-100 text-amber-700' },
            { name: 'qwen3:8b', badge: 'Analytical', speed: '20–90s', quality: 'Best', hardware: 'GPU / Apple Silicon', use: 'Technical, analytical docs', color: 'border-rose-200 bg-rose-50/50', badgeColor: 'bg-rose-100 text-rose-700' },
          ].map(({ name, badge, speed, quality, hardware, use, color, badgeColor }) => (
            <div key={name} className={`rounded-xl border-2 ${color} p-6 transition-all duration-200 hover:-translate-y-1 hover:shadow-lg`}>
              <div className="mb-3 flex items-center justify-between">
                <span className="text-sm font-bold text-stone-800">{name}</span>
                <span className={`rounded-full px-3 py-0.5 text-xs font-semibold ${badgeColor}`}>{badge}</span>
              </div>
              <div className="space-y-1.5 text-xs text-stone-600">
                <div className="flex justify-between"><span>Speed</span><span className="font-medium text-stone-800">{speed}</span></div>
                <div className="flex justify-between"><span>Quality</span><span className="font-medium text-stone-800">{quality}</span></div>
                <div className="flex justify-between"><span>Hardware</span><span className="font-medium text-stone-800">{hardware}</span></div>
                <div className="flex justify-between"><span>Best for</span><span className="font-medium text-stone-800">{use}</span></div>
              </div>
            </div>
          ))}
        </div>
        <div className="mt-8 flex items-center justify-center gap-4">
          <img src={doodleIcons} alt="" className="h-16 w-auto opacity-30" />
          <p className="text-xs text-stone-400">All models run locally via Ollama &middot; No GPU required</p>
          <img src={doodleIcons} alt="" className="h-16 w-auto scale-x-[-1] opacity-30" />
        </div>
      </section>

      {/* ── How It Works Section ────────────────────────────────────────── */}
      <section ref={howItWorksRef} className="mx-auto max-w-6xl px-6 pb-16 md:px-8 md:pb-24">
        <div className="mb-10 text-center">
          <span className="inline-flex items-center gap-2 rounded-full bg-rose-50 px-4 py-1.5 text-xs font-medium text-rose-700">
            <span className="inline-block h-2 w-2 rounded-full bg-rose-400" />
            How It Works
          </span>
          <h2 className="mt-4 text-3xl font-bold text-stone-800 md:text-4xl">Three Simple Steps</h2>
          <p className="mx-auto mt-2 max-w-lg text-stone-500">From rough AI text to natural human expression in minutes.</p>
        </div>
        <div className="flex flex-col items-center gap-8 md:flex-row md:items-start md:gap-0">
          {[
            { step: '1', title: 'Upload or Paste', desc: 'Drop a PDF, DOCX, image, or paste text directly.', img: uploadIllustration, alt: 'Upload area illustration' },
            { step: '2', title: 'AI Rewrites Naturally', desc: 'Choose tone, strength, and model. The engine rewrites while preserving meaning.', img: aiHumanization, alt: 'AI humanization visual' },
            { step: '3', title: 'Export Polished PDF', desc: 'Copy the result or download a professional PDF report with analytics.', img: pencilMascot, alt: 'Pencil mascot character' },
          ].map(({ step, title, desc, img, alt }, i) => (
            <div key={step} className="flex flex-1 flex-col items-center px-4 text-center">
              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-rose-100 text-base font-bold text-rose-700 shadow-sm">{step}</div>
              <img src={img} alt={alt} className="mb-4 h-32 w-auto rounded-xl object-contain" />
              <h3 className="mb-1 text-sm font-bold text-stone-800">{title}</h3>
              <p className="max-w-xs text-xs leading-relaxed text-stone-500">{desc}</p>
              {i < 2 && <span className="mt-4 hidden text-2xl text-rose-300 md:block">⟶</span>}
            </div>
          ))}
        </div>
        <div className="mt-10 text-center">
          <span className="inline-flex items-center gap-2 text-xs text-stone-400">
            <span className="text-rose-300">✦</span> Takes 3–90 seconds depending on model and length <span className="text-rose-300">✦</span>
          </span>
        </div>
      </section>

      {/* ── Help / FAQ Section ──────────────────────────────────────────── */}
      <section ref={helpRef} className="mx-auto max-w-3xl px-6 pb-16 md:px-8 md:pb-24">
        <div className="mb-10 text-center">
          <span className="inline-flex items-center gap-2 rounded-full bg-rose-50 px-4 py-1.5 text-xs font-medium text-rose-700">
            <span className="inline-block h-2 w-2 rounded-full bg-rose-400" />
            Help
          </span>
          <h2 className="mt-4 text-3xl font-bold text-stone-800 md:text-4xl">Frequently Asked Questions</h2>
          <p className="mx-auto mt-2 max-w-lg text-stone-500">Everything you need to know about VijayaMuchata.</p>
        </div>
        <div className="space-y-3">
          {[
            { q: 'Does it work offline?', a: 'Yes. VijayaMuchata runs 100% locally using Ollama. No internet connection is needed after the initial model download.' },
            { q: 'Which model should I choose?', a: 'Start with gemma2:2b — it works on most laptops. For better academic tone, try gemma2:9b. For analytical rewriting, use qwen3:8b (requires a GPU or Apple Silicon for good performance).' },
            { q: 'Does it support research papers?', a: 'Absolutely. The Academic tone mode combined with gemma2:9b produces natural scholarly rewriting. You can upload PDFs directly for extraction.' },
            { q: 'Is my data private?', a: 'Completely. Everything runs on your machine. No text is sent to the cloud, no data is logged externally, and no API calls leave your computer.' },
            { q: 'Does it work on Mac/Linux?', a: 'Yes. VijayaMuchata supports Windows, macOS (Intel and Apple Silicon), and Linux. Apple Silicon Macs get significantly faster performance via Metal.' },
          ].map(({ q, a }, i) => (
            <div key={i} className="overflow-hidden rounded-xl border border-stone-200 bg-white/60 transition-all duration-200">
              <button
                onClick={() => setOpenFaq(openFaq === i ? null : i)}
                className="flex w-full items-center justify-between px-5 py-4 text-left text-sm font-medium text-stone-800 transition-colors hover:bg-rose-50"
              >
                {q}
                <span className={`ml-4 text-lg text-rose-400 transition-transform duration-200 ${openFaq === i ? 'rotate-45' : ''}`}>+</span>
              </button>
              <div
                className={`overflow-hidden transition-all duration-300 ${
                  openFaq === i ? 'max-h-60 px-5 pb-4' : 'max-h-0'
                }`}
              >
                <p className="text-sm leading-relaxed text-stone-500">{a}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* ── App Section ────────────────────────────────────────────────── */}
      <div ref={appSectionRef} className="mx-auto max-w-2xl px-4 pb-8">
        <div className="space-y-5 rounded-2xl bg-white p-6 shadow-lg">

          {/* File Upload Area */}
          <div>
            <label className="mb-2 flex items-center gap-2 text-sm font-medium text-gray-700">
              <img src={pencilMascot} alt="" className={`h-5 w-5 ${loading ? 'animate-bounce' : ''}`} />
              Upload a document
            </label>
            <div
              onDrop={handleDrop}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onClick={() => fileInputRef.current?.click()}
              className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 transition-colors ${
                dragOver
                  ? 'border-indigo-500 bg-indigo-50'
                  : 'border-gray-300 bg-gray-50 hover:border-gray-400 hover:bg-gray-100'
              }`}
            >
              <svg className="mb-2 h-7 w-7 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
              </svg>
              <p className="text-sm text-gray-500">
                <span className="font-medium text-indigo-600">Click to upload</span>{' '}
                or drag and drop
              </p>
              <p className="mt-1 text-xs text-gray-400">
                PDF, DOCX, PNG, or JPG (max 10 MB)
              </p>
              <input
                ref={fileInputRef}
                type="file"
                accept={ACCEPTED_TYPES}
                onChange={handleFileSelect}
                className="hidden"
              />
            </div>
          </div>

          {/* Upload Progress / Result */}
          {uploading && (
            <div className="flex items-center gap-3 rounded-xl border border-gray-200 bg-gray-50 p-4">
              <svg className="h-5 w-5 animate-spin text-indigo-600" viewBox="0 0 24 24" fill="none">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
              </svg>
              <span className="text-sm text-gray-700">
                {isOcr ? 'Running OCR on' : 'Extracting text from'}{' '}
                <strong>{uploadedFile}</strong>...
              </span>
            </div>
          )}

          {/* Upload Error */}
          {uploadError && (
            <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              {uploadError}
            </div>
          )}

          {/* Extracted Text Preview */}
          {extractedText && !uploading && (
            <div className="space-y-3 rounded-xl border border-gray-200 bg-gray-50 p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm text-gray-600">
                  <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                  <span><strong>{uploadedFile}</strong> &mdash; {extractedText.length.toLocaleString()} characters</span>
                </div>
                <button
                  onClick={useExtractedText}
                  className="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white transition-colors hover:bg-indigo-700"
                >
                  Use this text
                </button>
              </div>
              <div className="max-h-40 overflow-y-auto whitespace-pre-wrap rounded-lg border border-gray-200 bg-white p-3 text-sm text-gray-700">
                {extractedText.slice(0, 2000)}
                {extractedText.length > 2000 && (
                  <span className="text-gray-400">... (truncated preview)</span>
                )}
              </div>
            </div>
          )}

          {/* Text Input */}
          <div>
            <label className="mb-2 block text-sm font-medium text-gray-700">
              Text to humanize
            </label>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Paste AI-generated or rough text here..."
              className="h-36 w-full resize-y rounded-xl border border-gray-200 p-4 text-gray-800 placeholder-gray-400 focus:border-transparent focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
            <div className="mt-1 flex justify-end">
              <span
                className={`text-sm ${
                  charCount > charLimitWarning
                    ? 'font-medium text-amber-500'
                    : 'text-gray-400'
                }`}
              >
                {charCount.toLocaleString()}/{MAX_CHARS.toLocaleString()}
                {charCount > charLimitWarning && ' (chunked)'}
              </span>
            </div>
          </div>

          {/* Controls */}
          <div className="grid grid-cols-4 gap-3">
            <div>
              <label className="mb-2 block text-sm font-medium text-gray-700">
                Tone
              </label>
              <select
                value={tone}
                onChange={(e) => setTone(e.target.value)}
                className="w-full rounded-xl border border-gray-200 bg-white p-2.5 text-sm text-gray-800 focus:border-transparent focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                {TONES.map((t) => (
                  <option key={t} value={t}>
                    {t.charAt(0).toUpperCase() + t.slice(1)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-2 block text-sm font-medium text-gray-700">
                Strength
              </label>
              <select
                value={strength}
                onChange={(e) => setStrength(e.target.value)}
                className="w-full rounded-xl border border-gray-200 bg-white p-2.5 text-sm text-gray-800 focus:border-transparent focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                {STRENGTHS.map((s) => (
                  <option key={s} value={s}>
                    {s.charAt(0).toUpperCase() + s.slice(1)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-2 block text-sm font-medium text-gray-700">
                Passes
              </label>
              <select
                value={passes}
                onChange={(e) => setPasses(Number(e.target.value))}
                className="w-full rounded-xl border border-gray-200 bg-white p-2.5 text-sm text-gray-800 focus:border-transparent focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                {PASSES.map((p) => (
                  <option key={p} value={p}>
                    {p} {p === 1 ? 'pass' : 'passes'}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-2 block text-sm font-medium text-gray-700">
                Model
              </label>
              <select
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                className="w-full rounded-xl border border-gray-200 bg-white p-2.5 text-sm text-gray-800 focus:border-transparent focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                {MODELS.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Model info card */}
          {selectedModel && (
            <div className="rounded-xl border border-indigo-100 bg-indigo-50 p-4">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-sm font-semibold text-indigo-800">
                  {selectedModel.label}
                </span>
                <button
                  onClick={handleWarmup}
                  disabled={warmingUp}
                  className="rounded-lg bg-indigo-600 px-3 py-1 text-xs font-medium text-white transition-colors hover:bg-indigo-700 disabled:opacity-50"
                >
                  {warmingUp ? 'Warming...' : 'Preload model'}
                </button>
              </div>
              <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-indigo-700">
                <span>Speed: <strong>{selectedModel.speed}</strong></span>
                <span>Latency: <strong>{selectedModel.latency}</strong></span>
                <span>Hardware: <strong>{selectedModel.hardware}</strong></span>
                <span>Best for: <strong>{selectedModel.useCase}</strong></span>
              </div>
              {warmupStatus && (
                <p className="mt-2 text-xs font-medium text-indigo-600">
                  {warmupStatus}
                </p>
              )}
            </div>
          )}

          {/* Progress Indicator (chunked mode) */}
          {progress.active && (
            <div className="space-y-2 rounded-xl border border-indigo-100 bg-indigo-50 p-4">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium text-indigo-700">
                  {modelName && modelName !== 'gemma2:2b'
                    ? `Large model processing chunk ${progress.current} of ${progress.total}`
                    : `Processing chunk ${progress.current} of ${progress.total}`
                  }
                </span>
                <span className="text-indigo-500">
                  {Math.round((progress.current / progress.total) * 100)}%
                </span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-indigo-200">
                <div
                  className="h-full rounded-full bg-indigo-600 transition-all duration-300"
                  style={{ width: `${(progress.current / progress.total) * 100}%` }}
                />
              </div>
              <div className="flex items-center justify-between text-xs text-indigo-400">
                <span>Elapsed: {elapsed}s</span>
                <span>Generation still active &mdash; please wait</span>
              </div>
            </div>
          )}

          {/* Progressive waiting UI (without chunk progress) */}
          {loading && !progress.active && (
            <div className="space-y-2 rounded-xl border border-rose-100 bg-rose-50 p-4">
              <div className="flex items-center justify-center gap-3">
                <div className="relative h-8 w-8">
                  <div className="absolute inset-0 animate-ping rounded-full bg-rose-200 opacity-30" />
                  <img src={loadingAnimation} alt="" className="relative h-8 w-8" />
                  <div className="shimmer-overlay" />
                </div>
                <span className="text-sm font-medium text-rose-700">
                  {modelName && modelName !== 'gemma2:2b' ? 'Large model processing...' : 'Processing...'}
                </span>
              </div>
              <div className="text-center text-xs text-rose-500">
                Elapsed: <strong>{elapsed}s</strong>
                {elapsed > 30 && (
                  <span className="ml-2 text-rose-400">
                    &mdash; Large models can take 1–2 minutes on CPU
                  </span>
                )}
              </div>
            </div>
          )}

          {/* Submit Button */}
          <button
            onClick={handleHumanize}
            disabled={loading || !text.trim()}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 font-medium text-white transition-colors duration-150 hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-gray-300"
          >
            {loading ? (
              <>
                <svg className="h-5 w-5 animate-spin" viewBox="0 0 24 24" fill="none">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                </svg>
                Humanizing...
              </>
            ) : (
              'Humanize'
            )}
          </button>

          {/* Keyboard hint */}
          {!loading && (
            <p className="text-center text-xs text-gray-400">
              Press Ctrl+Enter to humanize
            </p>
          )}

          {/* Error */}
          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              {error}
            </div>
          )}

          {/* Empty State */}
          {!text.trim() && !output && !loading && (
            <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-stone-200 bg-stone-50/50 p-8 text-center">
              <img src={emptyState} alt="" className="h-24 w-auto opacity-60" />
              <p className="text-sm text-stone-400">Paste or upload text to get started</p>
            </div>
          )}

          {/* Output */}
          {output && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-medium text-gray-700">
                  Humanized Output
                </h2>
                <div className="flex items-center gap-2">
                  <button
                    onClick={handlePdfDownload}
                    disabled={pdfExporting}
                    className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-indigo-600 transition-colors hover:bg-indigo-50 hover:text-indigo-800 disabled:opacity-50"
                  >
                    {pdfExporting ? (
                      <>
                        <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none">
                          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                        </svg>
                        Exporting...
                      </>
                    ) : (
                      <>
                        <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                        </svg>
                        PDF
                      </>
                    )}
                  </button>
                  <button
                    onClick={handleCopy}
                    className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-indigo-600 transition-colors hover:bg-indigo-50 hover:text-indigo-800"
                  >
                    {copied ? (
                      <>
                        <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                        </svg>
                        Copied!
                      </>
                    ) : (
                      <>
                        <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                        </svg>
                        Copy
                      </>
                    )}
                  </button>
                </div>
              </div>
              <div className="whitespace-pre-wrap rounded-xl border border-gray-200 bg-gray-50 p-4 text-gray-800">
                {output}
              </div>
            </div>
          )}
        </div>

      </div>

      {/* ── Footer ──────────────────────────────────────────────────────── */}
      <footer className="border-t border-stone-200 bg-stone-100/50 px-6 py-12">
        <div className="mx-auto max-w-6xl">
          <div className="mb-6 flex items-center justify-center gap-3">
            <span className="h-px flex-1 bg-stone-200" />
            <span className="text-xs text-rose-300">✦ &#x223C; &#x2661; &#x223C; ✦</span>
            <span className="h-px flex-1 bg-stone-200" />
          </div>
          <div className="mb-6 text-center">
            <p className="bg-gradient-to-r from-rose-900 to-amber-800 bg-clip-text text-base font-bold text-transparent">
              VijayaMuchata
            </p>
            <p className="mt-1 text-xs text-stone-400">Make AI Writing Feel Human Again</p>
          </div>
          <div className="mb-6 flex flex-wrap justify-center gap-x-6 gap-y-2 text-xs text-stone-400">
            <button onClick={() => scrollTo(featuresRef)} className="transition-colors hover:text-rose-700">Features</button>
            <button onClick={() => scrollTo(modelsRef)} className="transition-colors hover:text-rose-700">Models</button>
            <button onClick={() => scrollTo(helpRef)} className="transition-colors hover:text-rose-700">Help</button>
            <span>Local AI</span>
          </div>
          <p className="text-center text-xs text-stone-400">
            &copy; Copyright 2026 VijayaMuchata.tech &middot; Developed by Pavanreddy Kasara
          </p>
        </div>
      </footer>
    </div>
  )
}

export default App
