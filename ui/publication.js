export default function showPublication({ parentElement, data }) {
  const root = parentElement.querySelector(".irPublication");
  const find = (selector) => root.querySelector(selector);
  const { caption, hashtags, credits } = data.parts;
  const copy = [caption, hashtags].filter(Boolean).join("\n\n");
  // Keep the published text intact if an older render lacks the separate files.
  const complete = [copy, credits].filter(Boolean).join("\n\n") === data.full;
  root.classList.toggle("portrait", data.portrait);
  const paragraphs = (complete ? caption : data.full).split(/\n{2,}/).map((text) => {
    const paragraph = document.createElement("p");
    paragraph.textContent = text;
    return paragraph;
  });
  find(".publicationCaption").replaceChildren(...paragraphs);
  find(".publicationTags").textContent = complete ? hashtags : "";
  find(".publicationCredits").textContent = credits;
  find(".publicationVersion").textContent = data.version;
  find("details").hidden = !complete || !credits;
  find("details").open = false;
  find(".publicationText").scrollTop = 0;

  function bindCopy(selector, text, label, title = label) {
    const button = find(selector);
    const target = button.querySelector("span") || button;
    target.textContent = label;
    button.title = title;
    button.onclick = async () => {
      try {
        await navigator.clipboard.writeText(text);
        target.textContent = "Gekopieerd";
      } catch {
        target.textContent = "Kopiëren mislukt";
      }
      clearTimeout(button.resetLabel);
      button.resetLabel = setTimeout(() => (target.textContent = label), 1800);
    };
  }
  bindCopy(".copyAll", data.full, "Alles kopiëren inclusief credits");
  if (complete) bindCopy(".copyCaption", copy, "Kopieer caption", "Caption en hashtags kopiëren");
  else bindCopy(".copyCaption", data.full, "Kopieer tekst");
}
