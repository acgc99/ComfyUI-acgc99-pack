import { api } from "../../../scripts/api.js";
import { app } from "../../../scripts/app.js";


const SUPPORTED_NODES = new Set([
  "acgc99_SelectFolder",
  "acgc99_LoadImageFromFolder",
  "acgc99_LoadImageSeriallyFromFolder",
]);

const SERIAL_NODES = new Set([
  "acgc99_LoadImageSeriallyFromFolder",
]);
const SELECT_FOLDER_NODE = "acgc99_SelectFolder";


function setButtonLabel(node, button, label) {
  button.name = label;
  node.setDirtyCanvas(true, true);
}


function clearSerialSubmission(node) {
  const filenameWidget = node.widgets.find(
    (widget) => widget.name === "filename"
  );
  const submissionWidget = node.widgets.find(
    (widget) => widget.name === "queue_folder_submission"
  );

  if (filenameWidget) filenameWidget.value = "";
  if (submissionWidget) submissionWidget.value = false;
}


function getFolderValue(node, folderWidget) {
  const folderInput = node.inputs?.find((input) => input.name === "folder");
  if (folderInput?.link == null) return folderWidget.value;

  const link = app.graph?.getLink(folderInput.link);
  const source = link && app.graph.getNodeById(link.origin_id);
  if (source?.type !== SELECT_FOLDER_NODE || link.origin_slot !== 0) {
    throw new Error(
      "Queue Folder can only read a connected path directly from Select Folder"
    );
  }

  return source.widgets?.find((widget) => widget.name === "folder")?.value;
}


async function selectFolder(node, folderWidget, button, notifyChange = true) {
  button.disabled = true;
  try {
    const response = await api.fetchApi("/acgc99/select-folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ current: folderWidget.value }),
    });
    if (!response.ok) {
      throw new Error(`Request failed with status ${response.status}`);
    }

    const result = await response.json();
    if (result.status === "selected") {
      folderWidget.value = result.path;
      if (notifyChange) {
        folderWidget.callback?.(result.path);
      }
      node.setDirtyCanvas(true, true);
    } else if (result.status === "error") {
      throw new Error(result.error);
    }
  } catch (error) {
    console.error("Folder selection failed:", error);
    window.alert(`Folder selection failed: ${error.message}`);
  } finally {
    button.disabled = false;
  }
}


async function queueFolder(
  node,
  folderWidget,
  filenameWidget,
  submissionWidget,
  button
) {
  button.disabled = true;
  try {
    if (app.processingQueue) {
      throw new Error("Wait for the current queue submission to finish");
    }

    const folder = String(getFolderValue(node, folderWidget) ?? "").trim();
    if (!folder) {
      throw new Error("Select a folder first");
    }

    const response = await api.fetchApi("/acgc99/serial-image/list", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder }),
    });
    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.error ?? `Request failed with status ${response.status}`);
    }

    const files = result.files;
    if (!window.confirm(`Queue ${files.length} images as separate prompts?`)) {
      return;
    }

    try {
      for (let index = 0; index < files.length; index += 1) {
        filenameWidget.value = files[index];
        submissionWidget.value = true;
        setButtonLabel(node, button, `Queueing ${index + 1}/${files.length}`);

        const queued = await app.queuePrompt(0, 1);
        if (!queued) {
          throw new Error(`ComfyUI rejected prompt ${index + 1}`);
        }
      }
    } finally {
      clearSerialSubmission(node);
    }

    console.info(`Queued ${files.length} images as separate prompts.`);
  } catch (error) {
    console.error("Serial folder queue failed:", error);
    window.alert(`Serial folder queue failed: ${error.message}`);
  } finally {
    setButtonLabel(node, button, "Queue Folder");
    button.disabled = false;
  }
}


app.registerExtension({
  name: "ComfyUI-acgc99-pack.FolderPicker",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (!SUPPORTED_NODES.has(nodeData.name)) return;

    if (SERIAL_NODES.has(nodeData.name)) {
      const onConfigure = nodeType.prototype.onConfigure;
      nodeType.prototype.onConfigure = function () {
        onConfigure?.apply(this, arguments);

        // These values identify prompts created by Queue Folder. They can be
        // captured by workflow autosave while that queue is being assembled,
        // but must never make an ordinary Queue Prompt load a stale file.
        clearSerialSubmission(this);
      };
    }

    const onNodeCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      onNodeCreated?.apply(this, arguments);

      const node = this;
      const folderWidget = node.widgets.find(
        (widget) => widget.name === "folder"
      );
      const selectButton = node.addWidget(
        "button",
        "Select Folder",
        null,
        () => selectFolder(
          node,
          folderWidget,
          selectButton,
          !SERIAL_NODES.has(nodeData.name)
        )
      );

      if (SERIAL_NODES.has(nodeData.name)) {
        const filenameWidget = node.widgets.find(
          (widget) => widget.name === "filename"
        );
        filenameWidget.type = "hidden";
        filenameWidget.computeSize = () => [0, -4];
        const submissionWidget = node.widgets.find(
          (widget) => widget.name === "queue_folder_submission"
        );
        submissionWidget.type = "hidden";
        submissionWidget.computeSize = () => [0, -4];

        const queueButton = node.addWidget(
          "button",
          "Queue Folder",
          null,
          () => queueFolder(
            node,
            folderWidget,
            filenameWidget,
            submissionWidget,
            queueButton
          )
        );
      }
    };
  },
});
