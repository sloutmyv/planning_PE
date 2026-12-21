import { useId } from "react";

interface ColorPickerFieldProps {
  label?: string;
  value: string | null;
  onChange: (value: string | null) => void;
  id?: string;
  placeholder?: string;
  disabled?: boolean;
}

const HEX_COLOR_REGEX = /^#[0-9A-Fa-f]{6}$/;
const DEFAULT_PICKER_COLOR = "#3B82F6";

export default function ColorPickerField({
  label = "Couleur",
  value,
  onChange,
  id,
  placeholder = "#RRGGBB",
  disabled = false,
}: ColorPickerFieldProps) {
  const generatedId = useId();
  const textInputId = id ?? generatedId;
  const colorInputId = `${textInputId}-picker`;

  const textValue = value ?? "";
  const colorPickerValue = HEX_COLOR_REGEX.test(textValue)
    ? textValue
    : DEFAULT_PICKER_COLOR;

  const handleTextChange = (raw: string) => {
    const trimmed = raw.trim();
    if (trimmed === "") {
      onChange(null);
      return;
    }
    onChange(trimmed);
  };

  const handleColorChange = (hex: string) => {
    onChange(hex.toUpperCase());
  };

  const handleClear = () => {
    onChange(null);
  };

  return (
    <div className="space-y-1.5">
      <label
        htmlFor={textInputId}
        className="block text-sm font-medium text-slate-700"
      >
        {label}
      </label>
      <div className="flex items-center gap-2">
        <input
          id={colorInputId}
          type="color"
          value={colorPickerValue}
          onChange={(event) => handleColorChange(event.target.value)}
          disabled={disabled}
          aria-label={`Sélecteur visuel ${label.toLowerCase()}`}
          className="h-10 w-12 cursor-pointer rounded-md border border-slate-300 bg-white p-1 disabled:cursor-not-allowed disabled:opacity-50"
        />
        <input
          id={textInputId}
          type="text"
          value={textValue}
          onChange={(event) => handleTextChange(event.target.value)}
          placeholder={placeholder}
          maxLength={7}
          disabled={disabled}
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:cursor-not-allowed disabled:bg-slate-50"
        />
        <button
          type="button"
          onClick={handleClear}
          disabled={disabled || textValue === ""}
          className="h-10 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Effacer
        </button>
      </div>
      <p className="text-xs text-slate-500">Format hexadécimal optionnel (#RRGGBB).</p>
    </div>
  );
}
