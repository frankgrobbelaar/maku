import type { LucideIcon } from "lucide-react";
import { ToggleGroup } from "radix-ui";
import { cn } from "@/lib/utils";

interface SegmentedProps<T extends string> {
  label: string;
  value: T;
  options: readonly { value: T; label: string; icon?: LucideIcon }[];
  onChange: (value: T) => void;
  className?: string;
}

/**
 * One choice from a few, shown side by side (Clean names, Keep my names). Built on Radix's
 * ToggleGroup, so arrow keys move between the choices. A choice with an `icon` shows it alone
 * (cards or a list), its label said to screen readers and on hover.
 */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
  className,
}: SegmentedProps<T>) {
  return (
    <ToggleGroup.Root
      type="single"
      aria-label={label}
      value={value}
      onValueChange={(next) => {
        if (next) onChange(next as T); // clicking the chosen one again keeps it chosen
      }}
      className={cn("inline-flex gap-1 rounded-22 bg-well p-1", className)}
    >
      {options.map((option) => (
        <ToggleGroup.Item
          key={option.value}
          value={option.value}
          aria-label={option.icon ? option.label : undefined}
          title={option.icon ? option.label : undefined}
          className={cn(
            "press min-h-9 cursor-pointer rounded-18 font-bold text-fg-soft data-[state=on]:bg-accent data-[state=on]:font-extrabold data-[state=on]:text-on-accent",
            option.icon ? "inline-flex w-9 items-center justify-center" : "px-4",
          )}
        >
          {option.icon ? <option.icon aria-hidden="true" className="size-4" /> : option.label}
        </ToggleGroup.Item>
      ))}
    </ToggleGroup.Root>
  );
}
