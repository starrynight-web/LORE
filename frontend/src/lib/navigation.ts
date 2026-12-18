import {
  BookOpen,
  Cpu,
  FileText,
  Globe,
  LayoutDashboard,
  Mail,
  Network,
  Scan,
  Search,
  Shield,
  ShieldCheck,
  AlertTriangle,
  Plug,
  type LucideIcon,
} from 'lucide-react';

export interface NavView {
  tab: string;
  labelKey: string;
  fallback: string;
  icon: LucideIcon;
}

export interface NavDestination {
  id: 'overview' | 'ask' | 'library' | 'sources' | 'governance';
  labelKey: string;
  fallback: string;
  icon: LucideIcon;
  views: NavView[];
}

/**
 * Task-based destinations. Each existing tab id belongs to exactly one
 * destination, so deep links (command palette, overview cards) keep working.
 */
export const DESTINATIONS: NavDestination[] = [
  {
    id: 'overview',
    labelKey: 'nav.dest.overview',
    fallback: 'Overview',
    icon: LayoutDashboard,
    views: [{ tab: 'overview', labelKey: 'nav.dest.overview', fallback: 'Overview', icon: LayoutDashboard }],
  },
  {
    id: 'ask',
    labelKey: 'nav.dest.ask',
    fallback: 'Ask',
    icon: Search,
    views: [{ tab: 'rag', labelKey: 'nav.dest.ask', fallback: 'Ask', icon: Search }],
  },
  {
    id: 'library',
    labelKey: 'nav.dest.library',
    fallback: 'Library',
    icon: BookOpen,
    views: [
      { tab: 'documents', labelKey: 'nav.view.documents', fallback: 'Documents', icon: FileText },
      { tab: 'knowledge_grid', labelKey: 'nav.view.knowledge_grid', fallback: 'Knowledge graph', icon: Network },
      { tab: 'ocr', labelKey: 'nav.view.ocr', fallback: 'OCR studio', icon: Scan },
    ],
  },
  {
    id: 'sources',
    labelKey: 'nav.dest.sources',
    fallback: 'Sources',
    icon: Plug,
    views: [
      { tab: 'connectors', labelKey: 'nav.view.connectors', fallback: 'Connectors', icon: Globe },
      { tab: 'email_connect', labelKey: 'nav.view.email_connect', fallback: 'Email', icon: Mail },
      { tab: 'activity', labelKey: 'nav.view.activity', fallback: 'Ingestion activity', icon: Cpu },
    ],
  },
  {
    id: 'governance',
    labelKey: 'nav.dest.governance',
    fallback: 'Governance',
    icon: Shield,
    views: [
      { tab: 'review', labelKey: 'nav.view.review', fallback: 'Review queue', icon: AlertTriangle },
      { tab: 'audit', labelKey: 'nav.view.audit', fallback: 'Audit ledger', icon: ShieldCheck },
      { tab: 'governance_layers', labelKey: 'nav.view.governance_layers', fallback: 'Layers & policy', icon: Shield },
    ],
  },
];

export const SETTINGS_TABS = ['settings', 'api_connect', 'mcp_server', 'connect_lore'];

export function destinationForTab(tab: string): NavDestination | undefined {
  return DESTINATIONS.find((d) => d.views.some((v) => v.tab === tab));
}
