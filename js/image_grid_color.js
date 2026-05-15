import { app } from "../../scripts/app.js";

const NODE_CLASS = "ImageGridComposer";

function hideColorSwatch(widgets) {
  for (const widget of widgets || []) {
    if (widget.name !== "背景颜色" || !widget.element) continue;
    const colorInput =
      widget.element.querySelector?.('input[type="color"]')
      || widget.element.parentElement?.querySelector('input[type="color"]');
    if (colorInput) colorInput.style.display = "none";
  }
}

app.registerExtension({
  name: "ComfyUI.ImageGridComposer.ColorSwatch",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeType.ComfyClass !== NODE_CLASS && nodeData.name !== NODE_CLASS) {
      return;
    }

    const onNodeCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const result = onNodeCreated?.apply(this, arguments);
      hideColorSwatch(this.widgets);
      return result;
    };
  },
});
