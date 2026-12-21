export class CodeEditor {
  constructor(container, { initialCode = "", language = "python", onChange = null, onClipboardViolation = null } = {}) {
    this.container = container;
    this.language = language;
    this.onChange = onChange;
    this.onClipboardViolation = onClipboardViolation;
    this.view = null;
    this.fallbackTextarea = null;
    this._langCompartment = null;
    this._langs = null;
    this._suppressChange = false;
    this._pendingValue = initialCode;
  }

  async init() {
    this.container.innerHTML = "";
    try {
      const [cmMod, stateMod, viewMod, pyMod, jsMod, themeMod, cmdMod] = await Promise.all([
        import("https://esm.sh/codemirror@6.0.1"),
        import("https://esm.sh/@codemirror/state@6.4.1"),
        import("https://esm.sh/@codemirror/view@6.28.3"),
        import("https://esm.sh/@codemirror/lang-python@6.1.6"),
        import("https://esm.sh/@codemirror/lang-javascript@6.2.2"),
        import("https://esm.sh/@codemirror/theme-one-dark@6.1.2"),
        import("https://esm.sh/@codemirror/commands@6.6.0"),
      ]);

      const { basicSetup } = cmMod;
      const { EditorState, Compartment } = stateMod;
      const { EditorView, keymap } = viewMod;
      const { python } = pyMod;
      const { javascript } = jsMod;
      const { oneDark } = themeMod;
      const { indentWithTab } = cmdMod;

      this._langCompartment = new Compartment();
      this._langs = { python, javascript };

      const blockClipboard = EditorView.domEventHandlers({
        paste: (event) => {
          event.preventDefault();
          this.onClipboardViolation?.("paste_attempt", { source: "editor" });
          return true;
        },
        drop: (event) => {
          event.preventDefault();
          this.onClipboardViolation?.("paste_attempt", { source: "editor_drop" });
          return true;
        },
        copy: (event) => {
          event.preventDefault();
          this.onClipboardViolation?.("copy_attempt", { source: "editor" });
          return true;
        },
        cut: (event) => {
          event.preventDefault();
          this.onClipboardViolation?.("copy_attempt", { source: "editor_cut" });
          return true;
        },
        contextmenu: (event) => {
          event.preventDefault();
          this.onClipboardViolation?.("context_menu", { source: "editor" });
          return true;
        },
      });

      const updateListener = EditorView.updateListener.of((update) => {
        if (update.docChanged && !this._suppressChange && this.onChange) {
          this.onChange(update.state.doc.toString());
        }
      });

      const touchTheme = EditorView.theme({
        "&": { height: "100%", fontSize: "14px", backgroundColor: "#0e141d" },
        ".cm-scroller": {
          fontFamily: "var(--font-mono)",
          overflow: "auto",
          WebkitOverflowScrolling: "touch",
        },
        ".cm-content": {
          padding: "12px 0",
          minHeight: "100%",
        },
        ".cm-gutters": {
          backgroundColor: "#0c1017",
          borderRight: "1px solid #232c3d",
          color: "#6f7f96",
        },
      });

      const state = EditorState.create({
        doc: this._pendingValue,
        extensions: [
          basicSetup,
          keymap.of([indentWithTab]),
          oneDark,
          touchTheme,
          this._langCompartment.of(this._getLanguageExt(this.language)),
          blockClipboard,
          updateListener,
          EditorView.contentAttributes.of({
            autocapitalize: "off",
            autocorrect: "off",
            spellcheck: "false",
          }),
        ],
      });

      this.view = new EditorView({ state, parent: this.container });
    } catch {
      // Offline fallback if CDN is unreachable on isolated exam LAN
      const ta = document.createElement("textarea");
      ta.className = "editor-fallback";
      ta.value = this._pendingValue;
      ta.setAttribute("spellcheck", "false");
      ta.setAttribute("autocapitalize", "off");
      ta.setAttribute("autocorrect", "off");

      ta.addEventListener("input", () => {
        if (!this._suppressChange && this.onChange) {
          this.onChange(ta.value);
        }
      });
      ta.addEventListener("paste", (e) => {
        e.preventDefault();
        this.onClipboardViolation?.("paste_attempt", { source: "editor" });
      });
      ta.addEventListener("copy", (e) => {
        e.preventDefault();
        this.onClipboardViolation?.("copy_attempt", { source: "editor" });
      });
      ta.addEventListener("cut", (e) => {
        e.preventDefault();
        this.onClipboardViolation?.("copy_attempt", { source: "editor_cut" });
      });
      ta.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        this.onClipboardViolation?.("context_menu", { source: "editor" });
      });
      ta.addEventListener("keydown", (e) => {
        if (e.key === "Tab") {
          e.preventDefault();
          const start = ta.selectionStart;
          const end = ta.selectionEnd;
          ta.value = ta.value.substring(0, start) + "    " + ta.value.substring(end);
          ta.selectionStart = ta.selectionEnd = start + 4;
          if (!this._suppressChange && this.onChange) this.onChange(ta.value);
        }
      });

      this.container.appendChild(ta);
      this.fallbackTextarea = ta;
    }
  }

  _getLanguageExt(language) {
    if (!this._langs) return [];
    return language === "javascript" ? this._langs.javascript() : this._langs.python();
  }

  getValue() {
    if (this.view) return this.view.state.doc.toString();
    if (this.fallbackTextarea) return this.fallbackTextarea.value;
    return this._pendingValue;
  }

  setValue(code) {
    this._pendingValue = code ?? "";
    this._suppressChange = true;
    try {
      if (this.view) {
        this.view.dispatch({
          changes: { from: 0, to: this.view.state.doc.length, insert: this._pendingValue },
        });
      } else if (this.fallbackTextarea) {
        this.fallbackTextarea.value = this._pendingValue;
      }
    } finally {
      this._suppressChange = false;
    }
  }

  setLanguage(language) {
    this.language = language;
    if (this.view && this._langCompartment) {
      this.view.dispatch({
        effects: this._langCompartment.reconfigure(this._getLanguageExt(language)),
      });
    }
  }

  destroy() {
    if (this.view) {
      this.view.destroy();
      this.view = null;
    }
  }
}
