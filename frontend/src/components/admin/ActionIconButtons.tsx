import { Pencil, Trash2 } from "lucide-react";

export interface ActionIconButtonProps {
  onClick: () => void;
  label?: string;
  disabled?: boolean;
  className?: string;
}

const BASE_CLASSES =
  "inline-flex h-7 w-7 items-center justify-center rounded-md transition-colors focus:outline-none focus:ring-2 disabled:cursor-not-allowed disabled:opacity-40";

export function EditIconButton({
  onClick,
  label = "Modifier",
  disabled = false,
  className = "",
}: ActionIconButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={label}
      aria-label={label}
      className={`${BASE_CLASSES} text-slate-500 hover:bg-blue-50 hover:text-blue-600 focus:ring-blue-600 ${className}`.trim()}
    >
      <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
    </button>
  );
}

export function DeleteIconButton({
  onClick,
  label = "Supprimer",
  disabled = false,
  className = "",
}: ActionIconButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={label}
      aria-label={label}
      className={`${BASE_CLASSES} text-slate-400 hover:bg-red-50 hover:text-red-600 focus:ring-red-600 ${className}`.trim()}
    >
      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
    </button>
  );
}
