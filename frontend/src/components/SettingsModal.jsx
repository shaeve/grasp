import { useEffect, useState } from 'react'
import { getLlmSettings, putLlmSettings, testLlmSettings } from '../api.js'
import { maskKey } from '../lib/settings.js'

// Dark modal for choosing the LLM provider/model and entering an API key.
// The key is write-only: the backend stores it and only ever returns a mask,
// so the field shows a placeholder when a key is already set and an empty box
// means "keep the stored key".
export default function SettingsModal({ onClose }) {
  const [cfg, setCfg] = useState(null)
  const [provider, setProvider] = useState('groq')
  const [model, setModel] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [status, setStatus] = useState('')
  const [testing, setTesting] = useState(false)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    getLlmSettings()
      .then((r) => {
        setCfg(r)
        setProvider(r.provider || 'groq')
        setModel(r.model || '')
        setBaseUrl(r.base_url || '')
      })
      .catch((e) => setStatus('Could not load settings: ' + e.message))
  }, [])

  const body = () => ({
    provider,
    model,
    ...(apiKey ? { api_key: apiKey } : {}),
    ...(baseUrl ? { base_url: baseUrl } : {}),
  })

  const onTest = async () => {
    setTesting(true)
    setStatus('Testing connection…')
    try {
      const r = await testLlmSettings(body())
      setStatus(r.ok ? '✓ Connection works.' : '✗ ' + (r.error || 'Failed.'))
    } catch (e) {
      setStatus('✗ ' + e.message)
    } finally {
      setTesting(false)
    }
  }

  const onSave = async () => {
    setSaving(true)
    setStatus('Saving…')
    try {
      const r = await putLlmSettings(body())
      setCfg(r)
      setApiKey('')
      setStatus('✓ Saved.')
    } catch (e) {
      setStatus('✗ ' + e.message)
    } finally {
      setSaving(false)
    }
  }

  const models = (cfg && cfg.models && cfg.models[provider]) || []
  const keyPlaceholder = cfg && cfg.key_set
    ? 'Key stored (' + (cfg.key_masked || maskKey('')) + ') — leave blank to keep'
    : 'Paste your API key'

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-bg border border-surface rounded-lg w-full max-w-md p-6 text-textp"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-5">
          <h2 className="font-display font-semibold text-xl">Model settings</h2>
          <button onClick={onClose} className="text-texts hover:text-textp text-xl leading-none">×</button>
        </div>

        <label className="block text-sm text-texts mb-1">Provider</label>
        <select
          value={provider}
          onChange={(e) => setProvider(e.target.value)}
          className="w-full bg-surface/60 border border-surface rounded px-3 py-2 mb-4 text-textp"
        >
          {(cfg ? cfg.providers : [{ id: 'groq', label: 'Groq' }]).map((p) => (
            <option key={p.id} value={p.id}>{p.label}</option>
          ))}
        </select>

        <label className="block text-sm text-texts mb-1">Model</label>
        <input
          list="model-options"
          value={model}
          onChange={(e) => setModel(e.target.value)}
          placeholder="Model name"
          className="w-full bg-surface/60 border border-surface rounded px-3 py-2 mb-4 text-textp"
        />
        <datalist id="model-options">
          {models.map((m) => <option key={m} value={m} />)}
        </datalist>

        <label className="block text-sm text-texts mb-1">API key</label>
        <input
          type="password"
          value={apiKey}
          onChange={(e) => setApiKey(e.target.value)}
          placeholder={keyPlaceholder}
          className="w-full bg-surface/60 border border-surface rounded px-3 py-2 mb-4 text-textp"
        />

        <details className="mb-4">
          <summary className="text-sm text-texts cursor-pointer">Advanced: base URL</summary>
          <input
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            placeholder="Override the provider's default endpoint"
            className="w-full bg-surface/60 border border-surface rounded px-3 py-2 mt-2 text-textp"
          />
        </details>

        {status && <div className="text-sm text-texts mb-4">{status}</div>}

        <div className="flex items-center gap-3 justify-end">
          <button
            onClick={onTest}
            disabled={testing}
            className="text-sm px-4 py-2 rounded bg-surface hover:bg-accent/20 text-texts hover:text-textp border border-bg disabled:opacity-50"
          >
            {testing ? 'Testing…' : 'Test connection'}
          </button>
          <button
            onClick={onSave}
            disabled={saving}
            className="text-sm px-4 py-2 rounded bg-accent text-white hover:bg-accent/90 disabled:opacity-50"
          >
            {saving ? 'Saving…' : 'Save'}
          </button>
        </div>
      </div>
    </div>
  )
}
