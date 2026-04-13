import React, { useEffect, useRef } from 'react';
import { renderReact18 } from 'molstar/lib/mol-plugin-ui/react18';
import { Plugin } from 'molstar/lib/mol-plugin-ui/plugin';
import { DefaultPluginUISpec, PluginUISpec } from 'molstar/lib/mol-plugin-ui/spec';
import { PluginConfig } from 'molstar/lib/mol-plugin/config';
import { Color } from 'molstar/lib/mol-util/color';
import { PluginUIContext } from 'molstar/lib/mol-plugin-ui/context';
import { StateTransforms } from 'molstar/lib/mol-plugin-state/transforms';
import 'molstar/build/viewer/molstar.css';

interface Protein3DViewerProps {
  pdbId?: string;
  localPdbUrl?: string;
  plddt?: number[];
  selectedResidues?: number[];
  isGhostMode?: boolean;
  ghostPdbId?: string;
  primaryOpacity?: number;
  ghostOpacity?: number;
}

const Protein3DViewer: React.FC<Protein3DViewerProps> = ({
  pdbId,
  localPdbUrl,
  plddt,
  selectedResidues = [],
  isGhostMode = false,
  ghostPdbId,
  primaryOpacity = 0.85,
  ghostOpacity = 0.2
}) => {
  const parentRef = useRef<HTMLDivElement>(null);
  const pluginRef = useRef<PluginUIContext | null>(null);
  const initializedRef = useRef(false);

  // Initialize Mol* plugin once
  useEffect(() => {
    if (initializedRef.current || !parentRef.current) return;
    initializedRef.current = true;

    const init = async () => {
      const spec: PluginUISpec = {
        ...DefaultPluginUISpec(),
        layout: {
          initial: {
            isExpanded: false,
            showControls: true,
            controlsDisplay: 'reactive' as any,
          },
        },
        components: {
          remoteState: 'none',
        },
        config: [
          [PluginConfig.Viewport.ShowExpand, false],
          [PluginConfig.Viewport.ShowControls, true],
          [PluginConfig.Viewport.ShowSettings, false],
          [PluginConfig.Viewport.ShowSelectionMode, false],
          [PluginConfig.Viewport.ShowAnimation, false],
        ],
      };

      const plugin = new PluginUIContext(spec);
      await plugin.init();
      pluginRef.current = plugin;

      const renderer = plugin.canvas3d?.props.renderer;
      if (renderer) {
        plugin.canvas3d?.setProps({
          renderer: { ...renderer, backgroundColor: Color(0xf0f2f5) }
        });
      }

      renderReact18(<Plugin plugin={plugin} />, parentRef.current!);
    };

    init();

    return () => {
      if (pluginRef.current) {
        pluginRef.current.dispose();
        pluginRef.current = null;
        initializedRef.current = false;
      }
    };
  }, []);

  // Load structures when props change
  useEffect(() => {
    const plugin = pluginRef.current;
    if (!plugin || (!pdbId && !localPdbUrl)) return;

    let cancelled = false;

    const loadStructures = async () => {
      await plugin.clear();

      try {
        let url = pdbId ? `https://files.rcsb.org/download/${pdbId}.pdb` : localPdbUrl;
        if (!url || cancelled) return;

        const data = await plugin.builders.data.download({ url, isBinary: false });
        if (cancelled) return;

        const trajectory = await plugin.build().to(data).apply(StateTransforms.Model.TrajectoryFromPDB).commit();
        const model = await plugin.build().to(trajectory).apply(StateTransforms.Model.ModelFromTrajectory).commit();
        const structure = await plugin.build().to(model).apply(StateTransforms.Model.StructureFromModel).commit();

        await plugin.builders.structure.representation.addRepresentation(structure, {
          type: 'cartoon',
          color: plddt ? 'uncertainty' : 'chain-id',
          typeParams: { alpha: primaryOpacity }
        } as any);

        if (isGhostMode && ghostPdbId && !cancelled) {
          const gData = await plugin.builders.data.download({ url: `https://files.rcsb.org/download/${ghostPdbId}.pdb` });
          const gTrajectory = await plugin.build().to(gData).apply(StateTransforms.Model.TrajectoryFromPDB).commit();
          const gModel = await plugin.build().to(gTrajectory).apply(StateTransforms.Model.ModelFromTrajectory).commit();
          const gStructure = await plugin.build().to(gModel).apply(StateTransforms.Model.StructureFromModel).commit();

          await plugin.builders.structure.representation.addRepresentation(gStructure, {
            type: 'cartoon',
            color: 'uniform',
            colorParams: { value: Color(0x666666) },
            typeParams: { alpha: ghostOpacity }
          });
        }

        if (!cancelled) plugin.managers.camera.reset();
      } catch (e) {
        if (!cancelled) console.error("Failed to load structures", e);
      }
    };

    loadStructures();
    return () => { cancelled = true; };
  }, [pdbId, localPdbUrl, plddt, isGhostMode, ghostPdbId, primaryOpacity, ghostOpacity]);

  return (
    <div
      ref={parentRef}
      className="viewer-container"
    />
  );
};

export default Protein3DViewer;
