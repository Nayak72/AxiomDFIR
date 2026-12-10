import React, { useId, useState } from 'react';

export function HelpTip({ text, label = 'More information' }) {
  const [open, setOpen] = useState(false);
  const tipId = useId();
  return (
    <span className="help-tip">
      <button
        type="button"
        className="help-trigger"
        aria-label={label}
        aria-expanded={open}
        aria-describedby={open ? tipId : undefined}
        onClick={() => setOpen((x) => !x)}
        onBlur={(e) => {
          if (!e.currentTarget.parentElement.contains(e.relatedTarget)) {
            setOpen(false);
          }
        }}
      >
        ?
      </button>
      {open && (
        <span id={tipId} className="help-text" role="tooltip">
          {text}
        </span>
      )}
    </span>
  );
}
