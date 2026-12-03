import type { ComponentType } from "react";

/**
 * Inline action within a module's nav (e.g., "Add Source" under Sources).
 */
export interface InlineAction {
  label: string;
  href: string;
}

/**
 * A navigation item within a module's sidebar section.
 */
export interface NavItem {
  label: string;
  href: string;
  /** Segment of the URL path that identifies this view (e.g., "jobs", "library"). */
  viewId: string;
  /** Inline actions shown indented below this nav item. */
  actions?: InlineAction[];
}

/**
 * Subbar controls definition for a specific view within a module.
 */
export interface SubbarConfig {
  title: string;
  controls?: ComponentType;
}

/**
 * The module contract. Every module — Native or Sane App — implements this
 * to dock into the shell. See ADR-0003.
 */
export interface SaneModule {
  /** Unique identifier (lowercase, no spaces). Maps to route segment. */
  id: string;
  /** Display name shown in sidebar and toolbar. */
  name: string;
  /** Emoji or icon identifier for the sidebar. */
  icon: string;
  /** OKLCH hue value for the module's accent color (0-360). */
  accentHue: number;
  /** Navigation items shown when this module is expanded in the sidebar. */
  navItems: NavItem[];
  /**
   * Map of viewId → subbar config. The overview (module header click)
   * uses viewId "overview". Each nav item's viewId maps to its subbar.
   */
  subbarConfig: Record<string, SubbarConfig>;
  /** Component rendered in the toolbar when this module is active. */
  toolbarControls?: ComponentType;
  /** Component rendered as this module's card on the Sane Dashboard. */
  dashboardCard?: ComponentType;
  /** Base route path (e.g., "/quarry"). Derived from id if not specified. */
  basePath?: string;
}

/**
 * Domain definition — a work context within a Sane instance.
 */
export interface SaneDomain {
  id: string;
  label: string;
  /** OKLCH color string for the domain ribbon. */
  color: string;
  /** Module IDs active in this domain. */
  moduleIds: string[];
}
