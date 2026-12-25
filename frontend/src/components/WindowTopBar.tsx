"use client";

import { useTheme } from "next-themes";
import { CheckIcon, SearchIcon, SlidersHorizontalIcon } from "lucide-react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

const menuTrigger =
  "rounded-md px-1.5 py-0.5 text-xs font-medium text-[var(--ag-text-secondary)] transition-colors outline-none hover:text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] aria-expanded:text-[var(--ag-text-primary)]";

const itemClass = "cursor-pointer rounded-md px-2.5 py-1.5 text-xs font-medium";

type TabMenuItem = { tab: string; label: string };

function TabMenu({
  label,
  items,
  strong,
  onTabChange,
}: {
  label: string;
  items: TabMenuItem[];
  strong?: boolean;
  onTabChange: (tab: string) => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className={cn(menuTrigger, strong && "text-[var(--ag-text-primary)]")}>
        {label}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-48 rounded-lg p-1">
        {items.map((item) => (
          <DropdownMenuItem
            key={item.tab}
            className={itemClass}
            onClick={() => onTabChange(item.tab)}
          >
            {item.label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function ViewMenu() {
  const { theme, setTheme } = useTheme();
  const options = [
    { value: "light", label: "Light theme" },
    { value: "dark", label: "Dark theme" },
    { value: "system", label: "Match system" },
  ];
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className={menuTrigger}>View</DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-44 rounded-lg p-1">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="text-[11px] text-[var(--ag-text-muted)]">
            Appearance
          </DropdownMenuLabel>
          {options.map((option) => (
            <DropdownMenuItem
              key={option.value}
              className={itemClass}
              onClick={() => setTheme(option.value)}
            >
              <span className="flex-1">{option.label}</span>
              {theme === option.value ? <CheckIcon className="size-3.5" /> : null}
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function WindowMenu() {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className={menuTrigger}>Window</DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-44 rounded-lg p-1">
        <DropdownMenuItem className={itemClass} onClick={() => window.location.reload()}>
          Reload
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          className={itemClass}
          onClick={() => {
            if (document.fullscreenElement) void document.exitFullscreen();
            else void document.documentElement.requestFullscreen?.();
          }}
        >
          Full screen
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export interface WindowTopBarProps {
  onTabChange: (tab: string) => void;
  onOpenSearch: () => void;
}

export function WindowTopBar({ onTabChange, onOpenSearch }: WindowTopBarProps) {
  return (
    <div className="hidden h-8 shrink-0 items-center justify-between border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-shell)] px-3 select-none md:flex">
      <div className="flex items-center gap-1">
        <TabMenu
          label="Lore"
          strong
          onTabChange={onTabChange}
          items={[
            { tab: "overview", label: "Overview" },
            { tab: "rag", label: "Ask" },
            { tab: "governance_layers", label: "Governance" },
          ]}
        />
        <TabMenu
          label="Workspace"
          onTabChange={onTabChange}
          items={[
            { tab: "documents", label: "Documents" },
            { tab: "knowledge_grid", label: "Knowledge graph" },
            { tab: "ocr", label: "OCR studio" },
            { tab: "review", label: "Review queue" },
            { tab: "audit", label: "Audit ledger" },
          ]}
        />
        <ViewMenu />
        <WindowMenu />
      </div>

      <div className="flex items-center gap-1">
        <button
          type="button"
          onClick={onOpenSearch}
          aria-label="Search workspace (Ctrl+K)"
          className="inline-flex size-6 items-center justify-center rounded-md text-[var(--ag-text-muted)] transition-colors hover:bg-[var(--ag-bg-control)] hover:text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
        >
          <SearchIcon className="size-3.5" />
        </button>
        <button
          type="button"
          onClick={() => onTabChange("settings")}
          aria-label="Settings"
          className="inline-flex size-6 items-center justify-center rounded-md text-[var(--ag-text-muted)] transition-colors hover:bg-[var(--ag-bg-control)] hover:text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
        >
          <SlidersHorizontalIcon className="size-3.5" />
        </button>
      </div>
    </div>
  );
}
