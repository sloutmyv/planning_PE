import { useState, type ChangeEvent } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Database,
  Download,
  FileJson,
  Loader2,
  Play,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { ApiError } from "../../lib/api";
import {
  downloadJsonExport,
  importJsonDump,
  type JsonImportMode,
  type JsonImportResponse,
} from "../../lib/exportApi";

interface DumpPreview {
  formatVersion: string | null;
  exportedAt: string | null;
  tableCount: number | null;
}

interface ValidationState {
  signature: string;
  mode: JsonImportMode;
}

interface ImportErrorState {
  message: string;
  status?: number;
  context?: Record<string, unknown>;
}

function hashString(input: string): string {
  let hash = 0x811c9dc5;
  for (let i = 0; i < input.length; i += 1) {
    hash ^= input.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16);
}

function buildFileSignature(file: File, content: string): string {
  return `${file.name}:${file.size}:${file.lastModified}:${hashString(content)}`;
}

async function readFileAsText(file: File): Promise<string> {
  if (typeof file.text === "function") {
    return file.text();
  }
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      resolve(typeof reader.result === "string" ? reader.result : "");
    };
    reader.onerror = () => {
      reject(new Error("Impossible de lire le fichier sélectionné."));
    };
    reader.readAsText(file, "utf-8");
  });
}

function extractDumpPreview(parsed: unknown): DumpPreview | null {
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return null;
  }
  const obj = parsed as Record<string, unknown>;
  const formatVersion =
    typeof obj.format_version === "string" || typeof obj.format_version === "number"
      ? String(obj.format_version)
      : null;
  const exportedAt = typeof obj.exported_at === "string" ? obj.exported_at : null;
  const tableCount =
    obj.data && typeof obj.data === "object" && !Array.isArray(obj.data)
      ? Object.keys(obj.data as Record<string, unknown>).length
      : null;

  return { formatVersion, exportedAt, tableCount };
}

function formatError(err: unknown, fallback: string): ImportErrorState {
  if (err instanceof ApiError) {
    let message = err.message;
    if (err.status === 403) {
      message = `Accès refusé (403) : ${err.message}`;
    } else if (err.status === 422) {
      message = `Validation impossible (422) : ${err.message}`;
    }
    return {
      message,
      status: err.status,
      context: err.context,
    };
  }
  if (err instanceof TypeError) {
    return {
      message: "Erreur réseau : impossible de contacter le serveur.",
    };
  }
  if (err instanceof Error && err.message.trim().length > 0) {
    return { message: err.message };
  }
  return { message: fallback };
}

export default function SauvegardePage() {
  // Export state
  const [exporting, setExporting] = useState(false);
  const [exportSuccess, setExportSuccess] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  // Import state
  const [selectedFilename, setSelectedFilename] = useState<string | null>(null);
  const [fileSignature, setFileSignature] = useState<string | null>(null);
  const [parsedDump, setParsedDump] = useState<unknown>(null);
  const [preview, setPreview] = useState<DumpPreview | null>(null);
  const [parseError, setParseError] = useState<string | null>(null);

  const [mode, setMode] = useState<JsonImportMode>("merge");
  const [validation, setValidation] = useState<ValidationState | null>(null);
  const [dryRunning, setDryRunning] = useState(false);
  const [applying, setApplying] = useState(false);
  const [importError, setImportError] = useState<ImportErrorState | null>(null);
  const [result, setResult] = useState<JsonImportResponse | null>(null);

  const isValidatedForCurrent =
    validation !== null &&
    fileSignature !== null &&
    validation.signature === fileSignature &&
    validation.mode === mode;

  const isBusy = dryRunning || applying;

  const handleDownloadExport = async () => {
    setExporting(true);
    setExportSuccess(null);
    setExportError(null);
    try {
      const filename = await downloadJsonExport();
      setExportSuccess(`Export téléchargé : ${filename}`);
    } catch (err) {
      const formatted = formatError(err, "Impossible de télécharger l'export JSON.");
      setExportError(formatted.message);
    } finally {
      setExporting(false);
    }
  };

  const handleFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0] ?? null;

    setParseError(null);
    setImportError(null);
    setResult(null);
    setValidation(null);
    setParsedDump(null);
    setPreview(null);
    setFileSignature(null);
    setSelectedFilename(file ? file.name : null);

    if (!file) {
      return;
    }

    try {
      const rawText = await readFileAsText(file);
      let parsed: unknown;
      try {
        parsed = JSON.parse(rawText);
      } catch {
        setParseError(
          `Le fichier « ${file.name} » ne contient pas un JSON valide. Vérifiez le format du fichier.`,
        );
        return;
      }

      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        setParseError(
          `Le fichier « ${file.name} » doit contenir un objet JSON racine valide.`,
        );
        return;
      }

      setParsedDump(parsed);
      setPreview(extractDumpPreview(parsed));
      setFileSignature(buildFileSignature(file, rawText));
    } catch (err) {
      setParseError(
        err instanceof Error ? err.message : "Impossible de lire le fichier sélectionné.",
      );
    }
  };

  const handleModeChange = (nextMode: JsonImportMode) => {
    if (nextMode === mode) {
      return;
    }
    setMode(nextMode);
    setValidation(null);
    setImportError(null);
    setResult(null);
  };

  const handleDryRun = async () => {
    if (parsedDump === null || fileSignature === null) {
      return;
    }
    setDryRunning(true);
    setImportError(null);
    setResult(null);
    setValidation(null);

    try {
      const response = await importJsonDump(parsedDump, { mode, dry_run: true });
      setResult(response);
      setValidation({ signature: fileSignature, mode });
    } catch (err) {
      setImportError(formatError(err, "Échec de la validation (dry-run) de l'import."));
    } finally {
      setDryRunning(false);
    }
  };

  const handleApplyImport = async () => {
    if (!isValidatedForCurrent || parsedDump === null) {
      return;
    }
    setApplying(true);
    setImportError(null);

    try {
      const response = await importJsonDump(parsedDump, { mode, dry_run: false });
      setResult(response);
      setValidation(null);
    } catch (err) {
      setImportError(formatError(err, "Échec de l'application de l'import JSON."));
    } finally {
      setApplying(false);
    }
  };

  const tableEntries = result ? Object.entries(result.tables) : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Exports &amp; Sauvegarde
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Exportez une sauvegarde complète au format JSON ou restaurez des données après simulation.
        </p>
      </div>

      {/* Carte 1 — Export JSON */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
        <div className="flex items-start gap-3">
          <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
            <Database className="h-5 w-5" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-900">
              Export JSON (sauvegarde complète)
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Génère un fichier JSON structuré contenant les 14 tables métier (services,
              départements, équipes, postes, utilisateurs, types d&apos;horaire, roulements
              journaliers, plans de roulement, affectations, créneaux de planning, jours fériés et
              tables de liaison).
            </p>
          </div>
        </div>

        <div className="flex items-start gap-2.5 rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900">
          <ShieldCheck className="h-4 w-4 mt-0.5 shrink-0 text-blue-600" aria-hidden="true" />
          <p>
            <strong>Sécurité :</strong> les secrets LDAP, les empreintes de mot de passe (
            <code className="rounded bg-blue-100 px-1 py-0.5 text-xs">password_hash</code>) et les
            clés techniques sont explicitement exclus de l&apos;export.
          </p>
        </div>

        {exportError && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          >
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
            <span>{exportError}</span>
          </div>
        )}

        {exportSuccess && (
          <div
            role="status"
            className="flex items-start gap-2.5 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          >
            <CheckCircle2
              className="h-4 w-4 mt-0.5 shrink-0 text-emerald-600"
              aria-hidden="true"
            />
            <span>{exportSuccess}</span>
          </div>
        )}

        <div>
          <button
            type="button"
            onClick={handleDownloadExport}
            disabled={exporting}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 transition-colors"
          >
            {exporting ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Download className="h-4 w-4" aria-hidden="true" />
            )}
            <span>{exporting ? "Génération en cours..." : "Télécharger l'export JSON"}</span>
          </button>
        </div>
      </section>

      {/* Carte 2 — Import JSON */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
        <div className="flex items-start gap-3">
          <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
            <Upload className="h-5 w-5" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-900">
              Import JSON (restauration)
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Importez un fichier d&apos;export JSON en deux étapes : validez d&apos;abord par
              simulation (dry-run), puis appliquez l&apos;import si le bilan est conforme.
            </p>
          </div>
        </div>

        {/* Sélection du fichier */}
        <div className="space-y-2">
          <label
            htmlFor="json-import-file"
            className="block text-sm font-medium text-slate-700"
          >
            Fichier de sauvegarde JSON
          </label>
          <input
            id="json-import-file"
            type="file"
            accept=".json,application/json"
            onChange={handleFileChange}
            disabled={isBusy}
            className="block w-full max-w-md rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-xs font-medium file:text-slate-700 hover:file:bg-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
          />
          {selectedFilename && !parseError && preview && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-700">
              <span className="inline-flex items-center gap-1.5 font-medium text-slate-900">
                <FileJson className="h-4 w-4 text-slate-500" aria-hidden="true" />
                {selectedFilename}
              </span>
              {preview.formatVersion !== null && (
                <span>
                  Version : <strong className="text-slate-900">{preview.formatVersion}</strong>
                </span>
              )}
              {preview.exportedAt !== null && (
                <span>
                  Exporté le : <strong className="text-slate-900">{preview.exportedAt}</strong>
                </span>
              )}
              {preview.tableCount !== null && (
                <span>
                  Tables dans <code className="text-[11px]">data</code> :{" "}
                  <strong className="text-slate-900">{preview.tableCount}</strong>
                </span>
              )}
            </div>
          )}
        </div>

        {parseError && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          >
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
            <span>{parseError}</span>
          </div>
        )}

        {/* Sélecteur de mode */}
        <fieldset className="space-y-3" disabled={isBusy}>
          <legend className="text-sm font-medium text-slate-700">Mode d&apos;import</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <label
              className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3.5 transition-colors ${
                mode === "merge"
                  ? "border-blue-600 bg-blue-50/50 ring-1 ring-blue-600"
                  : "border-slate-200 bg-white hover:bg-slate-50"
              }`}
            >
              <input
                type="radio"
                name="import-mode"
                value="merge"
                checked={mode === "merge"}
                onChange={() => handleModeChange("merge")}
                className="mt-0.5 h-4 w-4 text-blue-600 focus:ring-blue-600"
              />
              <div className="min-w-0">
                <span className="block text-sm font-semibold text-slate-900">
                  Fusionner (recommandé)
                </span>
                <span className="mt-0.5 block text-xs text-slate-600">
                  Upsert idempotent en préservant les données existantes non présentes dans le
                  fichier.
                </span>
              </div>
            </label>

            <label
              className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3.5 transition-colors ${
                mode === "replace"
                  ? "border-amber-600 bg-amber-50/60 ring-1 ring-amber-600"
                  : "border-slate-200 bg-white hover:bg-slate-50"
              }`}
            >
              <input
                type="radio"
                name="import-mode"
                value="replace"
                checked={mode === "replace"}
                onChange={() => handleModeChange("replace")}
                className="mt-0.5 h-4 w-4 text-amber-600 focus:ring-amber-600"
              />
              <div className="min-w-0">
                <span className="block text-sm font-semibold text-slate-900">
                  Remplacer toute la base
                </span>
                <span className="mt-0.5 block text-xs text-slate-600">
                  Supprime les données existantes avant de restaurer intégralement le fichier JSON.
                </span>
              </div>
            </label>
          </div>
        </fieldset>

        {mode === "replace" && (
          <div
            role="note"
            className="flex items-start gap-2.5 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900"
          >
            <AlertTriangle
              className="h-4 w-4 mt-0.5 shrink-0 text-amber-600"
              aria-hidden="true"
            />
            <p>
              <strong>Attention :</strong> le mode remplacement supprime les données existantes
              avant restauration. Les empreintes{" "}
              <code className="rounded bg-amber-100 px-1 py-0.5 text-xs">password_hash</code> des
              utilisateurs existants sont préservées par matricule.
            </p>
          </div>
        )}

        {/* Boutons workflow 2 étapes */}
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={handleDryRun}
            disabled={parsedDump === null || isBusy}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-800 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 transition-colors"
          >
            {dryRunning ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <ShieldAlert className="h-4 w-4 text-slate-600" aria-hidden="true" />
            )}
            <span>{dryRunning ? "Validation en cours..." : "Valider l'import (dry-run)"}</span>
          </button>

          <button
            type="button"
            onClick={handleApplyImport}
            disabled={!isValidatedForCurrent || isBusy}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold text-white focus:outline-none focus:ring-2 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 transition-colors ${
              mode === "replace"
                ? "bg-amber-600 hover:bg-amber-700 focus:ring-amber-600"
                : "bg-emerald-600 hover:bg-emerald-700 focus:ring-emerald-600"
            }`}
          >
            {applying ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Play className="h-4 w-4" aria-hidden="true" />
            )}
            <span>{applying ? "Application en cours..." : "Appliquer l'import"}</span>
          </button>
        </div>

        {/* Erreur d'import */}
        {importError && (
          <div
            role="alert"
            className="space-y-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          >
            <div className="flex items-start gap-2.5">
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{importError.message}</span>
            </div>
            {importError.context && Object.keys(importError.context).length > 0 && (
              <pre className="overflow-x-auto rounded border border-red-200 bg-white/80 p-2.5 text-xs text-red-900">
                {JSON.stringify(importError.context, null, 2)}
              </pre>
            )}
          </div>
        )}

        {/* Résumé des compteurs */}
        {result && (
          <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900">
                Bilan de l&apos;opération
              </h3>
              {result.dry_run ? (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-100 px-2.5 py-0.5 text-xs font-semibold text-blue-800">
                  Simulation (dry-run)
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Import appliqué
                </span>
              )}
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50">
                  <tr>
                    <th
                      scope="col"
                      className="px-4 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600"
                    >
                      Table
                    </th>
                    <th
                      scope="col"
                      className="px-4 py-2 text-right text-xs font-semibold uppercase tracking-wide text-slate-600"
                    >
                      Créés
                    </th>
                    <th
                      scope="col"
                      className="px-4 py-2 text-right text-xs font-semibold uppercase tracking-wide text-slate-600"
                    >
                      Mis à jour
                    </th>
                    <th
                      scope="col"
                      className="px-4 py-2 text-right text-xs font-semibold uppercase tracking-wide text-slate-600"
                    >
                      Ignorés
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {tableEntries.map(([tableName, counts]) => (
                    <tr key={tableName}>
                      <td className="px-4 py-2 font-mono text-xs text-slate-800">{tableName}</td>
                      <td className="px-4 py-2 text-right tabular-nums text-slate-700">
                        {counts.created}
                      </td>
                      <td className="px-4 py-2 text-right tabular-nums text-slate-700">
                        {counts.updated}
                      </td>
                      <td className="px-4 py-2 text-right tabular-nums text-slate-700">
                        {counts.skipped}
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot className="bg-slate-50 font-semibold text-slate-900">
                  <tr>
                    <td className="px-4 py-2">Total</td>
                    <td className="px-4 py-2 text-right tabular-nums">{result.total_created}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{result.total_updated}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{result.total_skipped}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
