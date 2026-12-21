import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, AlertTriangle, ArrowRight, Loader2 } from "lucide-react";
import type { DeletionBlockContext } from "../../lib/adminApi";
import Modal from "./Modal";

interface ReassignOption {
  id: number;
  label: string;
}

interface ConfirmDialogProps {
  isOpen: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  isLoading?: boolean;
  error?: string | null;
  blockedContext?: DeletionBlockContext | null;
  reassignOptions?: ReassignOption[];
  reassignLabel?: string;
  allowDetachWithoutTarget?: boolean;
  blockedHint?: { label: string; to: string };
  onConfirm: () => void;
  onCancel: () => void;
  onCloseEntity?: () => Promise<void>;
  onDetachAndDelete?: (targetId: number | null) => Promise<void>;
}

export default function ConfirmDialog({
  isOpen,
  title,
  message,
  confirmLabel = "Supprimer",
  isLoading = false,
  error = null,
  blockedContext = null,
  reassignOptions,
  reassignLabel = "Réaffecter vers",
  allowDetachWithoutTarget = false,
  blockedHint,
  onConfirm,
  onCancel,
  onCloseEntity,
  onDetachAndDelete,
}: ConfirmDialogProps) {
  const [selectedTargetId, setSelectedTargetId] = useState<string>("");

  useEffect(() => {
    if (!isOpen || !blockedContext) {
      setSelectedTargetId("");
      return;
    }
    if (reassignOptions && reassignOptions.length > 0) {
      setSelectedTargetId((prev) =>
        reassignOptions.some((opt) => String(opt.id) === prev)
          ? prev
          : String(reassignOptions[0].id),
      );
    } else {
      setSelectedTargetId("");
    }
  }, [isOpen, blockedContext, reassignOptions]);

  const hasReassignOptions = Boolean(reassignOptions && reassignOptions.length > 0);
  const canReassign = hasReassignOptions && Boolean(onDetachAndDelete);
  const canDetachAll = allowDetachWithoutTarget && Boolean(onDetachAndDelete);
  const canClose = Boolean(blockedContext?.can_close && onCloseEntity);

  const handleReassignAndDelete = async () => {
    if (!onDetachAndDelete || !selectedTargetId) {
      return;
    }
    const parsed = Number(selectedTargetId);
    if (Number.isNaN(parsed)) {
      return;
    }
    await onDetachAndDelete(parsed);
  };

  const handleDetachAllAndDelete = async () => {
    if (!onDetachAndDelete) {
      return;
    }
    await onDetachAndDelete(null);
  };

  const handleCloseEntity = async () => {
    if (!onCloseEntity) {
      return;
    }
    await onCloseEntity();
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onCancel}
      title={title}
      size={blockedContext ? "md" : "sm"}
    >
      <div className="space-y-4">
        <p className="text-sm text-slate-700">{message}</p>

        {blockedContext && (
          <div
            role="alert"
            className="space-y-3 rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-sm text-amber-900"
          >
            <div className="flex items-start gap-2.5">
              <AlertTriangle
                className="h-4 w-4 mt-0.5 shrink-0 text-amber-600"
                aria-hidden="true"
              />
              <div className="space-y-1 min-w-0">
                <p className="font-semibold">
                  Suppression bloquée — éléments liés actifs
                </p>
                <p className="text-xs text-amber-800">
                  {error ??
                    "Cet élément est encore référencé. Choisissez une action ci-dessous."}
                </p>
              </div>
            </div>

            {blockedContext.links.length > 0 && (
              <ul className="space-y-2 border-t border-amber-200/80 pt-2.5">
                {blockedContext.links.map((group) => (
                  <li key={group.type} className="text-xs">
                    <span className="font-semibold text-amber-950">
                      {group.label} ({group.count}) :
                    </span>{" "}
                    <span className="text-amber-900">
                      {group.items.map((item) => item.label).join(", ")}
                    </span>
                  </li>
                ))}
              </ul>
            )}

            {canReassign && reassignOptions && (
              <div className="space-y-1.5 border-t border-amber-200/80 pt-2.5">
                <label
                  htmlFor="confirm-reassign-target"
                  className="block text-xs font-medium text-amber-950"
                >
                  {reassignLabel}
                </label>
                <div className="flex flex-col sm:flex-row gap-2">
                  <select
                    id="confirm-reassign-target"
                    value={selectedTargetId}
                    onChange={(event) => setSelectedTargetId(event.target.value)}
                    disabled={isLoading}
                    className="flex-1 rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                  >
                    {reassignOptions.map((option) => (
                      <option key={option.id} value={option.id}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => void handleReassignAndDelete()}
                    disabled={isLoading || !selectedTargetId}
                    className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 focus:outline-none focus:ring-2 focus:ring-red-600 focus:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-60 whitespace-nowrap"
                  >
                    {isLoading && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
                    <span>Réaffecter et supprimer</span>
                  </button>
                </div>
              </div>
            )}

            {blockedHint && (
              <div className="border-t border-amber-200/80 pt-2.5">
                <Link
                  to={blockedHint.to}
                  onClick={onCancel}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700 hover:text-blue-800 hover:underline"
                >
                  <span>{blockedHint.label}</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            )}
          </div>
        )}

        {error && !blockedContext && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
          >
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onCancel}
            disabled={isLoading}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Annuler
          </button>

          {blockedContext ? (
            <>
              {canClose && (
                <button
                  type="button"
                  onClick={() => void handleCloseEntity()}
                  disabled={isLoading}
                  className="inline-flex items-center justify-center gap-2 rounded-lg border border-amber-300 bg-white px-4 py-2 text-sm font-semibold text-amber-800 hover:bg-amber-100 focus:outline-none focus:ring-2 focus:ring-amber-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {isLoading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                  <span>Clôturer aujourd&apos;hui</span>
                </button>
              )}
              {canDetachAll && (
                <button
                  type="button"
                  onClick={() => void handleDetachAllAndDelete()}
                  disabled={isLoading}
                  className="inline-flex items-center justify-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700 focus:outline-none focus:ring-2 focus:ring-red-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {isLoading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                  <span>Détacher tout et supprimer</span>
                </button>
              )}
            </>
          ) : (
            <button
              type="button"
              onClick={onConfirm}
              disabled={isLoading}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700 focus:outline-none focus:ring-2 focus:ring-red-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isLoading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              <span>{confirmLabel}</span>
            </button>
          )}
        </div>
      </div>
    </Modal>
  );
}
