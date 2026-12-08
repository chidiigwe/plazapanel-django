(function () {
  function initEditor(shell) {
    const textarea = shell.querySelector('textarea');
    const lineBox = shell.querySelector('[data-plaza-lines]');
    const copyBtn = shell.querySelector('[data-plaza-copy]');
    const wrapBtn = shell.querySelector('[data-plaza-wrap]');
    if (!textarea || !lineBox) return;

    textarea.classList.add('plaza-code-textarea');
    textarea.setAttribute('spellcheck', 'false');
    textarea.setAttribute('autocomplete', 'off');
    textarea.setAttribute('autocorrect', 'off');
    textarea.setAttribute('autocapitalize', 'off');

    function updateLines() {
      const count = Math.max(1, textarea.value.split('\n').length);
      let out = '';
      for (let i = 1; i <= count; i++) out += i + '\n';
      lineBox.textContent = out;
    }

    function syncScroll() {
      lineBox.scrollTop = textarea.scrollTop;
    }

    textarea.addEventListener('input', updateLines);
    textarea.addEventListener('scroll', syncScroll);
    textarea.addEventListener('keydown', function (e) {
      if (e.key === 'Tab') {
        e.preventDefault();
        const start = textarea.selectionStart;
        const end = textarea.selectionEnd;
        textarea.value = textarea.value.substring(0, start) + '    ' + textarea.value.substring(end);
        textarea.selectionStart = textarea.selectionEnd = start + 4;
        updateLines();
      }
    });

    if (copyBtn) {
      copyBtn.addEventListener('click', async function () {
        try {
          await navigator.clipboard.writeText(textarea.value);
          copyBtn.textContent = 'Copied';
          setTimeout(() => copyBtn.textContent = 'Copy', 1200);
        } catch (e) {
          textarea.select();
          document.execCommand('copy');
        }
      });
    }

    if (wrapBtn) {
      wrapBtn.addEventListener('click', function () {
        shell.classList.toggle('plaza-editor-wrap');
      });
    }

    updateLines();
  }

  document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('[data-plaza-editor-shell]').forEach(initEditor);
  });
})();
