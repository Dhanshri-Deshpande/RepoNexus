import React, { useEffect, useId, useRef, useState } from 'react';
import mermaid from 'mermaid';

let mermaidInitialized = false;

const MermaidChart = ({ chart }) => {
  const reactId = useId().replace(/:/g, '');
  const renderCountRef = useRef(0);
  const [svg, setSvg] = useState('');
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;

    const renderChart = async () => {
      if (!chart || !chart.trim()) {
        setSvg('');
        return;
      }

      if (!mermaidInitialized) {
        mermaid.initialize({
          startOnLoad: false,
          theme: 'dark',
          securityLevel: 'loose',
        });
        mermaidInitialized = true;
      }

      renderCountRef.current += 1;
      const elementId = `mermaid-${reactId}-${renderCountRef.current}`;

      try {
        const { svg: renderedSvg } = await mermaid.render(elementId, chart.trim());
        if (!cancelled) {
          setSvg(renderedSvg);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err?.message || 'Failed to render Mermaid diagram');
          setSvg('');
        }
      }
    };

    renderChart();
    return () => {
      cancelled = true;
    };
  }, [chart, reactId]);

  if (error) {
    return (
      <div className="my-4 rounded-lg border border-amber-500/30 bg-black/60 p-4">
        <p className="mb-2 text-xs text-amber-300">
          Diagram fallback (Mermaid render error: {error})
        </p>
        <pre className="overflow-x-auto font-mono text-xs text-white/85">
          <code>{chart}</code>
        </pre>
      </div>
    );
  }

  if (!svg) {
    return (
      <div className="my-4 rounded-lg border border-white/10 bg-black/40 p-4 text-xs text-white/60">
        Rendering architecture diagram...
      </div>
    );
  }

  return (
    <div
      className="my-4 flex justify-center overflow-x-auto rounded-lg border border-white/10 bg-black/40 p-4 [&_svg]:h-auto [&_svg]:max-w-full"
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
};

export default MermaidChart;
