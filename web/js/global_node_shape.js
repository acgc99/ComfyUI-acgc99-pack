import { app } from "../../../scripts/app.js";


const SETTING_ID = "acgc99.GlobalNodeShape.Shape";

const SHAPES = {
  default: null,
  box: 1,
  round: 2,
  card: 4,
};

// The selected shape is a display preference. Keep each node's workflow shape
// separately so changing this setting never replaces the value saved in a
// workflow.
const originalShapes = new WeakMap();
const patchedSerialization = new WeakSet();

let currentShape = "default";


function preserveShapeWhenSaving(node) {
  if (patchedSerialization.has(node)) return;

  patchedSerialization.add(node);
  const originalOnSerialize = node.onSerialize;

  node.onSerialize = function (data) {
    originalOnSerialize?.call(this, data);

    if (!originalShapes.has(this)) return;

    const originalShape = originalShapes.get(this);
    if (originalShape === undefined || originalShape === null) {
      delete data.shape;
    } else {
      data.shape = originalShape;
    }
  };
}


function rememberOriginalShape(node, overwrite = false) {
  if (overwrite || !originalShapes.has(node)) {
    originalShapes.set(node, node.shape);
  }

  preserveShapeWhenSaving(node);
}


function applyShape(node) {
  if (!node) return;

  if (!originalShapes.has(node)) {
    rememberOriginalShape(node);
  }

  node.shape = currentShape === "default"
    ? originalShapes.get(node)
    : SHAPES[currentShape];
}


function applyShapeToGraph() {
  for (const node of app.graph?._nodes ?? []) {
    applyShape(node);
  }

  app.graph?.setDirtyCanvas?.(true, true);
}


app.registerExtension({
  name: "ComfyUI-acgc99-pack.GlobalNodeShape",

  settings: [
    {
      id: SETTING_ID,
      name: "Global node shape",
      category: ["Appearance", "Nodes", "Global node shape"],
      type: "combo",
      defaultValue: "default",
      options: [
        { text: "Default", value: "default" },
        { text: "Box", value: "box" },
        { text: "Round", value: "round" },
        { text: "Card", value: "card" },
      ],
      tooltip:
        "Override the visual shape of all nodes. Default uses the shape stored in each workflow.",
      onChange: (newValue) => {
        currentShape = Object.hasOwn(SHAPES, newValue)
          ? newValue
          : "default";
        applyShapeToGraph();
      },
    },
  ],

  nodeCreated(node) {
    rememberOriginalShape(node);
    applyShape(node);
  },

  loadedGraphNode(node) {
    // nodeCreated runs before the workflow's properties have been restored.
    // Capture again here, when node.shape is the value from the workflow.
    rememberOriginalShape(node, true);
    applyShape(node);
  },

  async afterConfigureGraph() {
    applyShapeToGraph();
  },
});
