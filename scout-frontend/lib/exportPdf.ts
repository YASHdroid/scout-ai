// Prints one report through a hidden frame. "Save as PDF" keeps links clickable.
export function exportPdf(title: string, report: HTMLElement) {
  const frame = document.createElement("iframe");
  frame.style.cssText = "position:fixed;width:0;height:0;border:0";
  document.body.appendChild(frame);

  const doc = frame.contentDocument!;
  doc.title = title;

  const style = doc.createElement("style");
  style.textContent = `
    @page { margin: 18mm }
    body { font: 11pt/1.6 Georgia, serif; color: #111 }
    h1, h2, h3 { font-family: system-ui, sans-serif; break-after: avoid }
    a { color: #075985; overflow-wrap: anywhere }
    table { border-collapse: collapse; width: 100% }
    th, td { border: 1px solid #bbb; padding: 4px 8px; text-align: left }
    pre { white-space: pre-wrap }`;
  doc.head.appendChild(style);

  const heading = doc.createElement("h1");
  heading.textContent = title;
  doc.body.appendChild(heading);
  doc.body.appendChild(doc.importNode(report, true));

  frame.contentWindow!.onafterprint = () => frame.remove();
  frame.contentWindow!.focus();
  frame.contentWindow!.print();
}