import React, { useState } from 'react';
import { soundFx } from '../../utils/audio';
import { Tag, ArrowRight, Check, ExternalLink } from 'lucide-react';
import { useTranslation } from '../../i18n/LanguageContext.jsx';
import { useTauri } from '../../hooks/useTauri.js';
import { useStoreConfig, TEXT_SCALE_RANGE, SCREEN_ZOOM_RANGE } from '../../context/StoreConfigContext.jsx';
import { normalizePresetStyle } from '../../utils/presetTileStyle.js';

export default function LayoutSection({
  config,
  setConfig,
  saveConfigBatch,
  presets = [],
  onNavigateToPresets,
  onSaveStoreConfig
}) {
  const [darkMode, setDarkMode] = useState(() => (localStorage.getItem('pos_theme') || 'light') === 'dark');
  const [warmPalette, setWarmPalette] = useState(() => localStorage.getItem('pos_palette') === 'warm');
  const [soundOn, setSoundOn] = useState(() => soundFx.isSoundEnabled());
  const toggleDark = checked => {
    const next = checked ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('pos_theme', next);
    setDarkMode(checked);
  };
  const toggleWarm = checked => {
    if (checked) document.documentElement.setAttribute('data-palette', 'warm');
    else document.documentElement.removeAttribute('data-palette');
    localStorage.setItem('pos_palette', checked ? 'warm' : 'classic');
    setWarmPalette(checked);
  };
  const toggleSound = checked => {
    soundFx.setSoundEnabled(checked);
    setSoundOn(checked);
  };
  const { t } = useTranslation();
  const { openCustomerDisplay } = useTauri();
  const { fontSize, setFontSize, textScale, setTextScale, screenZoom, setScreenZoom } = useStoreConfig();

  const ACCENT_COLORS = [
    { id: 'indigo', name: t('settings.accent_indigo') || 'Indigo', hex: '#6366f1' },
    { id: 'emerald', name: t('settings.accent_emerald') || 'Smaragd', hex: '#10b981' },
    { id: 'blue', name: t('settings.accent_blue') || 'Klasická modrá', hex: '#3b82f6' },
    { id: 'amber', name: t('settings.accent_amber') || 'Jantar', hex: '#f59e0b' },
    { id: 'charcoal', name: t('settings.accent_charcoal') || 'Břidlice', hex: '#0f172a' },
    { id: 'rose', name: t('settings.accent_rose') || 'Růže', hex: '#f43f5e' },
    { id: 'purple', name: t('settings.accent_purple') || 'Fialová', hex: '#8b5cf6' }
  ];

  const NAVBAR_STYLES = [
    { id: 'standard', name: t('settings.navbar_style_standard') || 'Klasická lišta', desc: t('settings.navbar_desc_standard') || 'Plná šířka s plynulým rozostřením' },
    { id: 'floating', name: t('settings.navbar_style_floating') || 'Plovoucí ostrov', desc: t('settings.navbar_desc_floating') || 'Zaoblený dock odsazený od okrajů' },
    { id: 'slim', name: t('settings.navbar_style_slim') || 'Kompaktní lišta', desc: t('settings.navbar_desc_slim') || 'Výška 46px s plynule se rozpínajícím podsvíceným paprskem' }
  ];

  const handleUpdate = (updates) => {
    if (saveConfigBatch) {
      saveConfigBatch(updates);
    } else {
      setConfig(prev => ({ ...prev, ...updates }));
      if (onSaveStoreConfig) onSaveStoreConfig(updates);
    }
  };

  return (
    <div className="settings-grid-layout">
      {/* 🎛️ LEFT COLUMN: Preset Buttons & Catalog */}
      <div className="settings-grid-col">
        {/* 🎛️ Card 1: Product Grid Layout Settings */}
        <div className="settings-section-card">
          <div className="settings-section-header">
            <div>
              <h3 className="settings-section-title">
                <span>{t('settings.preset_layout_title') || 'Tlačítka a Dlaždice Sortimentu'}</span>
              </h3>
              <p className="settings-section-desc">
                {t('settings.preset_layout_desc') || 'Nastavte velikost, počet sloupců a barevný vzhled tlačítek pro rychlý prodej.'}
              </p>
            </div>
          </div>

        {/* Preset Columns Setting */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.grid_density_label') || 'Počet sloupců dlaždic'}
            </span>
            <span className="settings-toggle-subtitle">
              {(config.presetCategoryLayout || (() => {
                try {
                  return localStorage.getItem('pos_preset_category_layout') || 'rows';
                } catch {
                  return 'rows';
                }
              })()) === 'columns'
                ? t('settings.grid_columns_rows_only_hint')
                : (config.presetGridColumns === 'auto' || !config.presetGridColumns ? t('settings.grid_auto_desc') || 'Automatické přizpůsobení velikosti obrazovky' : `${t('settings.grid_fixed_desc') || 'Pevně nastaveno na {count} sloupce'}`.replace('{count}', config.presetGridColumns))}
            </span>
          </div>

          <div className="settings-segmented-group">
            {[
              { id: 'auto', label: 'Auto' },
              { id: '3', label: '3' },
              { id: '4', label: '4' },
              { id: '5', label: '5' },
              { id: '6', label: '6' }
            ].map(col => (
              <button
                key={col.id}
                type="button"
                className={`settings-segmented-btn ${(config.presetGridColumns || 'auto') === col.id ? 'active' : ''}`}
                onClick={() => handleUpdate({ presetGridColumns: col.id })}
              >
                {col.label}
              </button>
            ))}
          </div>
        </div>

        {/* Category Layout Setting (Rows vs Columns) */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.category_layout_label')}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.category_layout_desc')}
            </span>
          </div>

          <div className="settings-segmented-group">
            {[
              { id: 'rows', label: t('settings.category_layout_rows') },
              { id: 'columns', label: t('settings.category_layout_columns') }
            ].map(mode => {
              const activeMode = config.presetCategoryLayout || (() => {
                try {
                  return localStorage.getItem('pos_preset_category_layout') || 'rows';
                } catch {
                  return 'rows';
                }
              })();
              return (
                <button
                  key={mode.id}
                  type="button"
                  className={`settings-segmented-btn ${activeMode === mode.id ? 'active' : ''}`}
                  onClick={() => {
                    handleUpdate({ presetCategoryLayout: mode.id });
                    try {
                      localStorage.setItem('pos_preset_category_layout', mode.id);
                    } catch (e) {
                      console.warn(e);
                    }
                  }}
                >
                  {mode.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Show Category Chips Bar Toggle */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.show_category_chips_label')}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.show_category_chips_desc')}
            </span>
          </div>

          <label className="settings-switch-toggle">
            <input
              type="checkbox"
              checked={config.showCategoryChips !== undefined
                ? Boolean(config.showCategoryChips)
                : (() => {
                    try {
                      const saved = localStorage.getItem('pos_show_category_chips');
                      return saved === null ? true : saved === 'true';
                    } catch {
                      return true;
                    }
                  })()}
              onChange={e => {
                const next = e.target.checked;
                handleUpdate({ showCategoryChips: next });
                try {
                  localStorage.setItem('pos_show_category_chips', String(next));
                } catch (err) {
                  console.warn(err);
                }
              }}
            />
            <span className="settings-switch-slider" />
          </label>
        </div>

        {/* Preset Button Size Setting */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.preset_size_label') || 'Velikost tlačítek'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.preset_size_desc') || 'Výška a velikost písma dlaždic produktů na pokladně.'}
            </span>
          </div>

          <div className="settings-segmented-group">
            {[
              { id: 'compact', label: t('settings.preset_size_compact') || 'Kompaktní (S)' },
              { id: 'standard', label: t('settings.preset_size_standard') || 'Standardní (M)' },
              { id: 'large', label: t('settings.preset_size_large') || 'Velká (L)' }
            ].map(sz => (
              <button
                key={sz.id}
                type="button"
                className={`settings-segmented-btn ${(config.presetDensity || 'standard') === sz.id ? 'active' : ''}`}
                onClick={() => {
                  handleUpdate({ presetDensity: sz.id });
                  try {
                    localStorage.setItem('voltflow_pos_preset_density', sz.id);
                    localStorage.setItem('himmel_pos_preset_density', sz.id);
                  } catch (e) {
                    console.warn(e);
                  }
                }}
              >
                {sz.label}
              </button>
            ))}
          </div>
        </div>

        {/* Preset Button Style Setting */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.preset_style_label') || 'Barevný styl tlačítek'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.preset_style_desc') || 'Vzhled a provedení barevného odlišení kategorií.'}
            </span>
          </div>

          <div className="settings-segmented-group" style={{ flexWrap: 'wrap' }}>
            {[
              { id: 'tinted', label: t('settings.preset_style_tinted') || 'Tónovaná' },
              { id: 'color-fill', label: '█ ' + (t('settings.preset_style_color_fill') || 'Plná barva') }
            ].map(st => (
              <button
                key={st.id}
                type="button"
                className={`settings-segmented-btn ${normalizePresetStyle(config.presetButtonStyle) === st.id ? 'active' : ''}`}
                onClick={() => {
                  handleUpdate({ presetButtonStyle: st.id });
                  try {
                    localStorage.setItem('pos_preset_button_style', st.id);
                  } catch (e) {
                    console.warn(e);
                  }
                }}
              >
                {st.label}
              </button>
            ))}
          </div>
        </div>

        {/* VAT Rate on Presets */}
        <div className="settings-toggle-row">
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.show_preset_vat_label') || 'Zobrazovat sazbu DPH na tlačítkách'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.show_preset_vat_desc') || 'Zobrazí malé procento DPH na každé dlaždici. Vypněte pro neplátce DPH.'}
            </span>
          </div>

          <label className="settings-switch-toggle">
            <input
              type="checkbox"
              checked={config.showPresetVat === true}
              onChange={e => handleUpdate({ showPresetVat: e.target.checked })}
            />
            <span className="settings-switch-slider" />
          </label>
        </div>

        <div className="settings-toggle-row">
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">{t('settings.dark_mode_label') || 'Tmavý režim'}</span>
            <span className="settings-toggle-subtitle">{t('settings.dark_mode_desc') || 'Tmavé pozadí obrazovky pokladny.'}</span>
          </div>

          <label className="settings-switch-toggle">
            <input type="checkbox" checked={darkMode} onChange={e => toggleDark(e.target.checked)} />
            <span className="settings-switch-slider" />
          </label>
        </div>

        <div className="settings-toggle-row">
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">{t('settings.warm_palette_label') || 'Teplé barvy'}</span>
            <span className="settings-toggle-subtitle">{t('settings.warm_palette_desc') || 'Měkké, teplé barvy místo bílé a modrošedé. Platí jen na tomto počítači.'}</span>
          </div>

          <label className="settings-switch-toggle">
            <input type="checkbox" checked={warmPalette} onChange={e => toggleWarm(e.target.checked)} />
            <span className="settings-switch-slider" />
          </label>
        </div>

        <div className="settings-toggle-row">
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">{t('settings.sound_label') || 'Zvuky'}</span>
            <span className="settings-toggle-subtitle">{t('settings.sound_desc') || 'Zvukové potvrzení stisku tlačítek a plateb.'}</span>
          </div>

          <label className="settings-switch-toggle">
            <input type="checkbox" checked={soundOn} onChange={e => toggleSound(e.target.checked)} />
            <span className="settings-switch-slider" />
          </label>
        </div>

        <div className="settings-toggle-row">
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">{t('settings.inventory_enabled_label') || 'Skladové hospodářství (Sklad)'}</span>
            <span className="settings-toggle-subtitle">{t('settings.inventory_enabled_desc') || 'Zobrazí záložku Sklad, odpočet zásob při prodeji a skladové limity na produktech.'}</span>
          </div>

          <label className="settings-switch-toggle">
            <input
              type="checkbox"
              checked={Boolean(config.inventoryEnabled)}
              onChange={e => handleUpdate({ inventoryEnabled: e.target.checked })}
            />
            <span className="settings-switch-slider" />
          </label>
        </div>

        <div className="settings-toggle-row">
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">{t('settings.pohoda_export_enabled_label')}</span>
            <span className="settings-toggle-subtitle">{t('settings.pohoda_export_enabled_desc')}</span>
          </div>

          <label className="settings-switch-toggle">
            <input
              type="checkbox"
              checked={Boolean(config.pohodaExportEnabled)}
              onChange={e => handleUpdate({ pohodaExportEnabled: e.target.checked })}
            />
            <span className="settings-switch-slider" />
          </label>
        </div>

        <div className="settings-toggle-row">
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">{t('settings.price_check_enabled_label')}</span>
            <span className="settings-toggle-subtitle">{t('settings.price_check_enabled_desc')}</span>
          </div>

          <label className="settings-switch-toggle">
            <input
              type="checkbox"
              checked={Boolean(config.priceCheckEnabled)}
              onChange={e => handleUpdate({ priceCheckEnabled: e.target.checked })}
            />
            <span className="settings-switch-slider" />
          </label>
        </div>

        <div className="settings-toggle-row">
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">{t('settings.weighted_items_enabled_label')}</span>
            <span className="settings-toggle-subtitle">{t('settings.weighted_items_enabled_desc')}</span>
          </div>

          <label className="settings-switch-toggle">
            <input
              type="checkbox"
              checked={Boolean(config.weightedItemsEnabled)}
              onChange={e => handleUpdate({ weightedItemsEnabled: e.target.checked })}
            />
            <span className="settings-switch-slider" />
          </label>
        </div>
      </div>

      {/* 🎨 Card 2: Navbar Style & Accent Highlight Color */}
      <div className="settings-section-card">
        <div className="settings-section-header">
          <div>
            <h3 className="settings-section-title">
              <span>{t('settings.navbar_style_title') || 'Styl a rozvržení horní lišty (Navbar)'}</span>
            </h3>
            <p className="settings-section-desc">
              {t('settings.navbar_style_desc') || 'Zvolte vizuální styl horní navigační lišty a zvýrazňovací barvu.'}
            </p>
          </div>
        </div>

        {/* Navbar Style Selector */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.navbar_style_title') || 'Styl horní lišty'}
            </span>
            <span className="settings-toggle-subtitle">
              {NAVBAR_STYLES.find(s => s.id === (config.navbarStyle || 'floating'))?.desc || ''}
            </span>
          </div>

          <div className="settings-segmented-group">
            {NAVBAR_STYLES.map(st => (
              <button
                key={st.id}
                type="button"
                className={`settings-segmented-btn ${(config.navbarStyle || 'floating') === st.id ? 'active' : ''}`}
                onClick={() => {
                  handleUpdate({ navbarStyle: st.id });
                  try {
                    localStorage.setItem('voltflow_navbar_style', st.id);
                  } catch (e) {
                    console.warn(e);
                  }
                }}
              >
                {st.name}
              </button>
            ))}
          </div>
        </div>

        {/* Accent Highlight Color */}
        <div>
          <div style={{ marginBottom: '0.6rem' }}>
            <span className="settings-toggle-title">
              {t('settings.accent_color_title') || 'Zvýrazňovací barva (Akcent)'}
            </span>
            <p className="settings-section-desc" style={{ marginTop: '0.2rem' }}>
              {t('settings.accent_color_desc') || 'Barva aktivních záložek v horní liště a vybraných kategorií produktů.'}
            </p>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
            {ACCENT_COLORS.map(col => {
              const isSelected = (config.highlightColor || 'charcoal') === col.id;
              return (
                <button
                  key={col.id}
                  type="button"
                  onClick={() => {
                    handleUpdate({ highlightColor: col.id });
                    try {
                      localStorage.setItem('voltflow_highlight_color', col.id);
                    } catch (e) {
                      console.warn(e);
                    }
                    document.documentElement.setAttribute('data-accent', col.id);
                  }}
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '0.45rem',
                    padding: '0.4rem 0.75rem',
                    minHeight: '38px',
                    borderRadius: 'var(--radius-md)',
                    border: isSelected ? `2px solid ${col.hex}` : '1px solid var(--border-color)',
                    background: isSelected ? 'var(--bg-card)' : 'var(--bg-input)',
                    boxShadow: isSelected ? `0 2px 8px ${col.hex}40` : 'none',
                    cursor: 'pointer',
                    transition: 'all 0.15s ease',
                    fontSize: '0.82rem',
                    fontWeight: isSelected ? '800' : '600',
                    color: isSelected ? 'var(--text-primary)' : 'var(--text-secondary)',
                    whiteSpace: 'nowrap',
                    boxSizing: 'border-box'
                  }}
                >
                  <span
                    style={{
                      width: '12px',
                      height: '12px',
                      borderRadius: '50%',
                      background: col.hex,
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      boxShadow: `0 0 6px ${col.hex}60`,
                      flexShrink: 0
                    }}
                  >
                    {isSelected && <Check size={8} color="#ffffff" strokeWidth={3} />}
                  </span>
                  <span>{col.name}</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* 🏷️ Card 3: Preset Catalog Shortcut Banner */}
      <div className="settings-action-banner" style={{ background: 'rgba(99, 102, 241, 0.1)', borderColor: 'rgba(59, 130, 246, 0.3)' }}>
        <div>
          <div style={{ fontSize: '1.05rem', fontWeight: '700', display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.25rem', color: 'var(--text-primary)' }}>
            <Tag size={19} style={{ color: 'var(--accent-blue)' }} />
            <span>{t('settings.preset_catalog_banner_title') || 'Katalog produktů & Tlačítek sortimentu'}</span>
          </div>
          <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
            {(t('settings.preset_catalog_banner_desc') || 'Spravovat, přidávat a upravovat všech {count} rychlých produktů a kategorií.').replace('{count}', presets.length)}
          </div>
        </div>

        <button
          type="button"
          className="pay-btn pay-btn-card"
          style={{ height: '42px', padding: '0 1.25rem', fontSize: '0.85rem' }}
          onClick={onNavigateToPresets}
        >
          <span>{t('settings.open_catalog') || 'Otevřít Katalog'}</span>
          <ArrowRight size={16} />
        </button>
      </div>
      </div>

      {/* 📐 RIGHT COLUMN: Register Ergonomics & Customer Display */}
      <div className="settings-grid-col">
        {/* 📐 Card 3: Register Ergonomics & Layout */}
        <div className="settings-section-card">
        <div className="settings-section-header">
          <div>
            <h3 className="settings-section-title">
              <span>{t('settings.register_layout_title') || 'Ergonomie a Rozvržení Pokladny'}</span>
            </h3>
            <p className="settings-section-desc">
              {t('settings.register_layout_desc') || 'Přizpůsobení obrazovky pro praváky / leváky a starší obsluhu.'}
            </p>
          </div>
        </div>

        {/* Register Layout (2 Columns vs 3 Columns) */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.register_layout_mode') || 'Rozvržení pokladny (Layout)'}
            </span>
            <span className="settings-toggle-subtitle">
              {(config.registerLayout || 'two_column') === 'two_column'
                ? (t('settings.layout_two_column_desc') || 'Moderní široký katalog produktů s rychlým prodejem bez stacionární klávesnice')
                : (t('settings.layout_three_column_desc') || 'Klasické rozvržení s pevnou manuální klávesnicí vlevo a sortimentem uprostřed')}
            </span>
          </div>

          <div className="settings-segmented-group">
            {[
              { id: 'two_column', label: t('settings.layout_two_column') || '2 sloupce (Široký sortiment)' },
              { id: 'three_column', label: t('settings.layout_three_column') || '3 sloupce (Klasická klávesnice)' }
            ].map(layout => (
              <button
                key={layout.id}
                type="button"
                className={`settings-segmented-btn ${(config.registerLayout || 'two_column') === layout.id ? 'active' : ''}`}
                onClick={() => {
                  handleUpdate({ registerLayout: layout.id });
                  try {
                    localStorage.setItem('voltflow_pos_register_layout', layout.id);
                  } catch (e) {
                    console.warn(e);
                  }
                }}
              >
                {layout.label}
              </button>
            ))}
          </div>
        </div>

        {/* Cart Position (Left vs Right) */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.cart_position_label') || 'Pozice košíku s účtenkou'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.cart_position_desc') || 'Umístění účtenkového košíku v rozvržení pokladny.'}
            </span>
          </div>

          <div className="settings-segmented-group">
            {[
              { id: 'left', label: t('settings.cart_left') || 'Vlevo (Standard)' },
              { id: 'right', label: t('settings.cart_right') || 'Vpravo' }
            ].map(pos => (
              <button
                key={pos.id}
                type="button"
                className={`settings-segmented-btn ${(config.cartPosition || 'left') === pos.id ? 'active' : ''}`}
                onClick={() => handleUpdate({ cartPosition: pos.id })}
              >
                {pos.label}
              </button>
            ))}
          </div>
        </div>

        {/* App-wide Font Size & Text Scaling */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.font_size_title') || 'Velikost písma a zobrazení'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.font_size_desc') || 'Globální škálování textu v celé aplikaci (pokladna, košík, přehledy).'}
            </span>
          </div>

          <div className="settings-segmented-group" style={{ flexWrap: 'wrap' }}>
            {[
              { id: 'sm', label: t('settings.font_size_sm') || 'Malé (88%)' },
              { id: 'md', label: t('settings.font_size_md') || 'Normální (100%)' },
              { id: 'lg', label: t('settings.font_size_lg') || 'Velké (112%)' },
              { id: 'xl', label: t('settings.font_size_xl') || 'Extra velké (125%)' }
            ].map(sz => (
              <button
                key={sz.id}
                type="button"
                className={`settings-segmented-btn ${fontSize === sz.id ? 'active' : ''}`}
                onClick={() => setFontSize(sz.id)}
              >
                {sz.label}
              </button>
            ))}
          </div>
        </div>

        {/* Fine calibration: text size and screen zoom (per screen, kept in localStorage) */}
        {[
          {
            id: 'text-scale',
            title: t('settings.text_scale_title') || 'Velikost textu',
            desc: t('settings.text_scale_desc') || 'Jemné doladění písma; mezery a tlačítka se zvětší s ním.',
            value: textScale,
            range: TEXT_SCALE_RANGE,
            onChange: setTextScale
          },
          {
            id: 'screen-zoom',
            title: t('settings.screen_zoom_title') || 'Přiblížení obrazovky',
            desc: t('settings.screen_zoom_desc') || 'Zvětší nebo zmenší celou aplikaci včetně ikon a rámečků. Zákaznický displej se nemění.',
            value: screenZoom,
            range: SCREEN_ZOOM_RANGE,
            onChange: setScreenZoom
          }
        ].map(slider => (
          <div key={slider.id} className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
            <div className="settings-toggle-label-wrap">
              <label className="settings-toggle-title" htmlFor={slider.id}>{slider.title}</label>
              <span className="settings-toggle-subtitle">{slider.desc}</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', minWidth: '16rem' }}>
              <input
                id={slider.id}
                type="range"
                min={slider.range.min}
                max={slider.range.max}
                step={slider.range.step}
                value={slider.value}
                onChange={e => slider.onChange(e.target.value)}
                style={{ flex: 1, minHeight: 'var(--touch-min)' }}
              />
              <span style={{ minWidth: '3.2rem', textAlign: 'right', fontWeight: 700 }}>{slider.value} %</span>
              <button
                type="button"
                className="settings-segmented-btn"
                disabled={slider.value === 100}
                onClick={() => slider.onChange(100)}
              >
                {t('settings.scale_reset') || 'Výchozí'}
              </button>
            </div>
          </div>
        ))}

        {/* Cart Item Style (Elevated Card vs Divided List vs Rounded Tile) */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.cart_item_style_label') || 'Vzhled položek v košíku'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.cart_item_style_desc') || 'Vyberte vizuální styl a strukturu položek v košíku.'}
            </span>
          </div>

          <div className="settings-segmented-group" style={{ flexWrap: 'wrap' }}>
            {[
              { id: 'elevated-card', label: '▍ ' + (t('settings.cart_item_style_elevated_card') || 'Moderní karta') },
              { id: 'divided-row', label: '☰ ' + (t('settings.cart_item_style_divided_row') || 'Dělený seznam') },
              { id: 'rounded-tile', label: '▢ ' + (t('settings.cart_item_style_rounded_tile') || 'Zaoblená dlaždice') }
            ].map(st => (
              <button
                key={st.id}
                type="button"
                className={`settings-segmented-btn ${(config.cartItemStyle || 'elevated-card') === st.id ? 'active' : ''}`}
                onClick={() => {
                  handleUpdate({ cartItemStyle: st.id });
                  try {
                    localStorage.setItem('pos_cart_item_style', st.id);
                  } catch (e) {
                    console.warn(e);
                  }
                }}
              >
                {st.label}
              </button>
            ))}
          </div>
        </div>

        {/* Button Responsiveness & Animations (Touchscreen Performance Mode) */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.touch_animations_title') || 'Odezva tlačítek & Animace'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.touch_animations_desc') || 'Okamžitá odezva bez zpoždění a pohybu je ideální pro dotykové notebooky a rychlý prodej.'}
            </span>
          </div>

          <div className="settings-segmented-group">
            {[
              { id: 'instant', label: t('settings.touch_animations_instant') || '⚡ Okamžitá (Bez animací)' },
              { id: 'animated', label: t('settings.touch_animations_animated') || '✨ Plynulé animace' }
            ].map(m => (
              <button
                key={m.id}
                type="button"
                className={`settings-segmented-btn ${(config.buttonAnimationMode || 'instant') === m.id ? 'active' : ''}`}
                onClick={() => {
                  handleUpdate({ buttonAnimationMode: m.id });
                  try {
                    localStorage.setItem('voltflow_button_animation_mode', m.id);
                  } catch (e) {
                    console.warn(e);
                  }
                  document.documentElement.setAttribute('data-button-animation', m.id);
                }}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        {/* Shift Summary Widget Placement */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.shift_widget_position_title') || 'Umístění přehledu směny'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.shift_widget_position_desc') || 'Umístění widgetu denního přehledu tržeb a rychlé uzávěrky.'}
            </span>
          </div>

          <div className="settings-segmented-group" style={{ flexWrap: 'wrap' }}>
            {[
              { id: 'hidden', label: t('settings.shift_widget_pos_hidden') || 'Skrytý' },
              { id: 'bottom_presets', label: t('settings.shift_widget_pos_presets') || 'Pod sortimentem' },
              { id: 'under_cart', label: t('settings.shift_widget_pos_cart') || 'Pod košíkem' },
              { id: 'keypad', label: t('settings.shift_widget_pos_keypad') || 'Na klávesnici' }
            ].map(pos => (
              <button
                key={pos.id}
                type="button"
                className={`settings-segmented-btn ${(config.shiftWidgetPosition || 'hidden') === pos.id ? 'active' : ''}`}
                onClick={() => {
                  handleUpdate({ shiftWidgetPosition: pos.id });
                  try {
                    localStorage.setItem('voltflow_shift_widget_position', pos.id);
                  } catch (e) {
                    console.warn(e);
                  }
                }}
              >
                {pos.label}
              </button>
            ))}
          </div>
        </div>

        {/* High-Legibility Mode */}
        <div className="settings-toggle-row" style={{ borderBottom: '1px solid var(--border-color)', paddingBottom: '0.9rem' }}>
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.high_legibility_label') || 'Vysoká čitelnost (High-Legibility Mode)'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.high_legibility_desc') || 'Zvětší dlaždice produktů o 25 % a ztuční texty pro snadný dotyk bez brýlí na menších displejích.'}
            </span>
          </div>

          <label className="settings-switch-toggle">
            <input
              type="checkbox"
              checked={config.highLegibilityMode || false}
              onChange={e => handleUpdate({ highLegibilityMode: e.target.checked })}
            />
            <span className="settings-switch-slider" />
          </label>
        </div>

        {/* Windows Touch Keyboard Auto-Open */}
        <div className="settings-toggle-row">
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.touch_keyboard_title') || 'Automatické otevření dotykové klávesnice Windows'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.touch_keyboard_desc') || 'Při zadávání názvu vlastní položky nebo na dotykové obrazovce automaticky vyvolá systémovou klávesnici Windows (TabTip).'}
            </span>
          </div>

          <label className="settings-switch-toggle">
            <input
              type="checkbox"
              checked={config.autoOpenTouchKeyboard || false}
              onChange={e => handleUpdate({ autoOpenTouchKeyboard: e.target.checked })}
            />
            <span className="settings-switch-slider" />
          </label>
        </div>
      </div>

      {/* 📺 Card 4: Customer LCD Display Settings */}
      <div className="settings-section-card">
        <div className="settings-section-header">
          <div>
            <h3 className="settings-section-title">
              <span>{t('settings.customer_display_title') || 'Zákaznický LCD Displej'}</span>
            </h3>
            <p className="settings-section-desc">
              {t('settings.customer_display_desc') || 'Nastavení druhé obrazovky otočené k zákazníkovi nebo mobilního náhledu.'}
            </p>
          </div>
        </div>

        <div className="settings-field">
          <label className="settings-label">
            {t('settings.customer_display_greeting') || 'Uvítací text na zákaznickém displeji'}
          </label>
          <input
            type="text"
            className="settings-input"
            value={config.customerDisplayTitle || ''}
            onChange={e => setConfig({ ...config, customerDisplayTitle: e.target.value })}
            onBlur={e => handleUpdate({ customerDisplayTitle: e.target.value })}
            placeholder="např. Vítejte v Potravinách U Nádraží"
          />
        </div>

        <div className="settings-toggle-row">
          <div className="settings-toggle-label-wrap">
            <span className="settings-toggle-title">
              {t('settings.customer_display_auto_sleep_label') || 'Automaticky zhasínat displej při vypnutí pokladny'}
            </span>
            <span className="settings-toggle-subtitle">
              {t('settings.customer_display_auto_sleep_desc') || 'Při kliknutí na "Vypnout pokladnu" přepne zákaznický displej do úsporného černého režimu.'}
            </span>
          </div>

          <label className="settings-switch-toggle">
            <input
              type="checkbox"
              checked={config.customerDisplayAutoSleep !== false}
              onChange={e => handleUpdate({ customerDisplayAutoSleep: e.target.checked })}
            />
            <span className="settings-switch-slider" />
          </label>
        </div>

        <div style={{ marginTop: '16px', display: 'flex', justifyContent: 'flex-start' }}>
          <button
            type="button"
            className="settings-action-btn"
            style={{ display: 'inline-flex', alignItems: 'center', gap: '8px', minHeight: '40px', padding: '0 16px', whiteSpace: 'nowrap' }}
            onClick={openCustomerDisplay}
          >
            <ExternalLink size={16} />
            <span>{t('settings.customer_display_open_btn') || 'Otevřít okno zákaznického displeje'}</span>
          </button>
        </div>
      </div>
      </div>
    </div>
  );
}
