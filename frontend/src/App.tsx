
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { Grid, OrbitControls } from '@react-three/drei'
import type { Group, MeshStandardMaterial } from 'three'
import {
  Activity,
  AlertTriangle,
  Bot,
  Boxes,
  Crosshair,
  Drone,
  Gauge,
  Map,
  Radio,
  Shield,
  Signal,
  Truck,
  Wifi,
  Play,
  Pause,
  RotateCcw,
  SkipForward,
  Plus,
} from 'lucide-react'
import {
  getSimulationState,
  getSimulationMetrics,
  getSimulationTerrain,
  startSimulation,
  pauseSimulation,
  resetSimulation,
  stepSimulation,
  createAgent,
  createTask,
  type AgentSnapshot,
  type TaskSnapshot,
  type SimulationSnapshot,
  type SimulationMetrics,
  type TerrainSnapshot,
  type TerrainCell,
} from './api'
import './App.css'

const roleDetails: Record<string, {
  name: string
  description: string
  color: string
}> = {
  drone: {
    name: 'Recon Drone',
    description: 'Aerial reconnaissance',
    color: '#35d6ff',
  },
  rescue_robot: {
    name: 'Rescue Unit',
    description: 'Ground rescue',
    color: '#a78bfa',
  },
  supply_unit: {
    name: 'Supply Unit',
    description: 'Supply delivery',
    color: '#f5b942',
  },
}

const terrainColors: Record<number, string> = {
  0: '#263b49',
  1: '#354453',
  2: '#176b91',
  3: '#9a6445',
  4: '#185e50',
  5: '#75602c',
}

function getAgentName(agent: AgentSnapshot) {
  return roleDetails[agent.role]?.name ?? agent.role
}

function getAgentColor(agent: AgentSnapshot) {
  return roleDetails[agent.role]?.color ?? '#35d6ff'
}

function getAgentDescription(agent: AgentSnapshot) {
  return roleDetails[agent.role]?.description ?? agent.role
}

function formatStatus(status: string) {
  return status.replaceAll('_', ' ').replace(/\b\w/g, (letter) =>
    letter.toUpperCase(),
  )
}

function getPriority(priority: number) {
  return ({
    1: 'Low',
    2: 'Medium',
    3: 'High',
    4: 'Critical',
  } as Record<number, string>)[priority] ?? 'Unknown'
}

function formatPercent(value: number | null | undefined) {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return 'N/A'
  }
  return `${(value * 100).toFixed(1)}%`
}

function formatNumber(value: number | null | undefined, digits: number) {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return 'N/A'
  }
  return value.toFixed(digits)
}

function formatTicks(value: number | null | undefined) {
  const formatted = formatNumber(value, 2)
  return formatted === 'N/A' ? 'N/A' : `${formatted} ticks`
}

function getBuildingHeight(x: number, y: number) {
  return 1.5 + ((x * 7 + y * 3) % 4) * 0.55
}

function cellHash(x: number, y: number, salt: number): number {
  const value = Math.sin(x * 127.1 + y * 311.7 + salt * 74.7) * 43758.5453123
  return value - Math.floor(value)
}

function Building({
  position,
  height,
  x,
  y,
}: {
  position: [number, number, number]
  height: number
  x: number
  y: number
}) {
  const width = 0.76 + cellHash(x, y, 1) * 0.1
  const depth = 0.76 + cellHash(x, y, 2) * 0.1
  const damageScore = cellHash(x, y, 3)
  const damageTier: 'intact' | 'partial' | 'collapsed' =
    damageScore < 0.4 ? 'intact' : damageScore < 0.8 ? 'partial' : 'collapsed'

  if (damageTier === 'collapsed') {
    const coreHeight = Math.max(0.45, height * (0.35 + cellHash(x, y, 6) * 0.18))
    return (
      <group position={position}>
        {/* Foundation plinth */}
        <mesh position={[0, 0.045, 0]} receiveShadow>
          <boxGeometry args={[width + 0.06, 0.09, depth + 0.06]} />
          <meshStandardMaterial color="#1f2832" roughness={0.96} />
        </mesh>

        {/* Broken lower building core */}
        <mesh position={[-0.04, coreHeight / 2, -0.04]} castShadow receiveShadow>
          <boxGeometry args={[width * 0.72, coreHeight, depth * 0.68]} />
          <meshStandardMaterial color="#3b3c40" roughness={0.95} />
        </mesh>

        {/* Tilted concrete slab leaning on core */}
        <mesh
          position={[0.14, coreHeight * 0.48, 0.12]}
          rotation={[0.42, cellHash(x, y, 7) * 0.5 - 0.25, -0.52]}
          receiveShadow
        >
          <boxGeometry args={[width * 0.58, 0.08, depth * 0.5]} />
          <meshStandardMaterial color="#595755" roughness={0.98} />
        </mesh>

        {/* Contained rubble debris */}
        <mesh position={[0.28, 0.1, -0.22]} rotation={[0.3, 0.8, 0.2]}>
          <dodecahedronGeometry args={[0.14, 0]} />
          <meshStandardMaterial color="#6e5c50" roughness={1} />
        </mesh>
        <mesh position={[-0.28, 0.09, 0.28]} rotation={[0.5, 1.2, 0.1]}>
          <dodecahedronGeometry args={[0.12, 0]} />
          <meshStandardMaterial color="#58524e" roughness={1} />
        </mesh>
        <mesh position={[0.04, 0.07, 0.32]} rotation={[0.2, 0.4, 0.3]}>
          <dodecahedronGeometry args={[0.09, 0]} />
          <meshStandardMaterial color="#7a685b" roughness={1} />
        </mesh>
      </group>
    )
  }

  const partial = damageTier === 'partial'
  const wallColor = partial ? '#39414a' : '#354453'
  const trimColor = partial ? '#272f38' : '#263340'
  const roofY = height + 0.04
  const floors = Math.max(2, Math.floor(height / 0.55))

  return (
    <group position={position}>
      {/* Foundation plinth */}
      <mesh position={[0, 0.05, 0]} receiveShadow>
        <boxGeometry args={[width + 0.06, 0.1, depth + 0.06]} />
        <meshStandardMaterial color="#222e39" roughness={0.95} />
      </mesh>

      {/* Main structure */}
      <mesh position={[0, height / 2, 0]} castShadow receiveShadow>
        <boxGeometry args={[width, height, depth]} />
        <meshStandardMaterial color={wallColor} roughness={0.86} />
      </mesh>

      {/* Rooftop parapet (full for intact, partial/missing corner for damaged) */}
      {partial ? (
        <>
          <mesh position={[0, roofY, -depth * 0.22]} receiveShadow>
            <boxGeometry args={[width + 0.04, 0.08, depth * 0.56]} />
            <meshStandardMaterial color={trimColor} roughness={0.92} />
          </mesh>
          <mesh position={[-width * 0.22, roofY, depth * 0.24]} receiveShadow>
            <boxGeometry args={[width * 0.52, 0.08, depth * 0.44]} />
            <meshStandardMaterial color="#2c2a2c" roughness={0.95} />
          </mesh>
        </>
      ) : (
        <mesh position={[0, roofY, 0]} receiveShadow>
          <boxGeometry args={[width + 0.04, 0.08, depth + 0.04]} />
          <meshStandardMaterial color={trimColor} roughness={0.9} />
        </mesh>
      )}

      {/* Mechanical roof unit */}
      <mesh
        position={[
          (cellHash(x, y, 4) - 0.5) * 0.22,
          roofY + 0.09,
          (cellHash(x, y, 5) - 0.5) * 0.22,
        ]}
        rotation={[0, partial ? 0.18 : 0, partial ? -0.08 : 0]}
        castShadow
      >
        <boxGeometry args={[width * 0.34, 0.14, depth * 0.3]} />
        <meshStandardMaterial
          color={partial ? '#4d4642' : '#4a5a68'}
          roughness={0.88}
        />
      </mesh>

      {/* Front, back, left & right window bands */}
      {Array.from({ length: floors }, (_, index) => {
        const wy = 0.38 + index * 0.48
        if (wy > height - 0.22) return null
        const lit = cellHash(x, y, 10 + index) > (partial ? 0.6 : 0.45)
        const winColor = lit ? '#d97757' : '#587085'
        const winEmissive = lit ? '#7c3020' : '#182c3b'
        const winIntensity = lit ? 0.28 : 0.08

        return (
          <group key={index}>
            <mesh position={[0, wy, depth / 2 + 0.008]}>
              <boxGeometry args={[width * 0.62, 0.18, 0.02]} />
              <meshStandardMaterial
                color={winColor}
                emissive={winEmissive}
                emissiveIntensity={winIntensity}
              />
            </mesh>
            <mesh position={[0, wy, -depth / 2 - 0.008]}>
              <boxGeometry args={[width * 0.62, 0.18, 0.02]} />
              <meshStandardMaterial
                color={winColor}
                emissive={winEmissive}
                emissiveIntensity={winIntensity * 0.7}
              />
            </mesh>
            <mesh position={[width / 2 + 0.008, wy, 0]}>
              <boxGeometry args={[0.02, 0.18, depth * 0.56]} />
              <meshStandardMaterial
                color={winColor}
                emissive={winEmissive}
                emissiveIntensity={winIntensity * 0.8}
              />
            </mesh>
            <mesh position={[-width / 2 - 0.008, wy, 0]}>
              <boxGeometry args={[0.02, 0.18, depth * 0.56]} />
              <meshStandardMaterial
                color={winColor}
                emissive={winEmissive}
                emissiveIntensity={winIntensity * 0.6}
              />
            </mesh>
          </group>
        )
      })}

      {/* Localized corner rubble for partially damaged buildings */}
      {partial && (
        <>
          <mesh position={[0.36, 0.08, 0.34]} rotation={[0.3, 0.5, 0.2]}>
            <dodecahedronGeometry args={[0.1, 0]} />
            <meshStandardMaterial color="#6e5a4f" roughness={1} />
          </mesh>
          <mesh position={[-0.35, 0.06, 0.36]} rotation={[0.1, 1.1, 0.4]}>
            <dodecahedronGeometry args={[0.08, 0]} />
            <meshStandardMaterial color="#58524e" roughness={1} />
          </mesh>
        </>
      )}
    </group>
  )
}

function RoadCell({
  position,
  x,
  y,
  terrainMap,
}: {
  position: [number, number, number]
  x: number
  y: number
  terrainMap: Record<string, number>
}) {
  const north = terrainMap[`${x}-${y - 1}`] === 0
  const south = terrainMap[`${x}-${y + 1}`] === 0
  const west = terrainMap[`${x - 1}-${y}`] === 0
  const east = terrainMap[`${x + 1}-${y}`] === 0
  const roadNeighborCount =
    Number(north) + Number(south) + Number(west) + Number(east)
  const isIntersection = roadNeighborCount >= 3
  const verticalOnly = (north || south) && !(east || west)
  const horizontalOnly = (east || west) && !(north || south)

  return (
    <group position={position}>
      {/* Road asphalt surface */}
      <mesh
        position={[0, 0.018, 0]}
        rotation={[-Math.PI / 2, 0, 0]}
        receiveShadow
      >
        <planeGeometry args={[0.98, 0.98]} />
        <meshStandardMaterial color="#1d2b38" roughness={0.96} />
      </mesh>

      {/* Non-overlapping lane markings & intersection box */}
      {isIntersection && (
        <mesh position={[0, 0.021, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.28, 0.28]} />
          <meshStandardMaterial color="#2b3d4e" roughness={0.92} />
        </mesh>
      )}
      {verticalOnly && (
        <mesh position={[0, 0.022, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.045, 0.46]} />
          <meshStandardMaterial color="#4e677a" roughness={0.85} />
        </mesh>
      )}
      {horizontalOnly && (
        <mesh position={[0, 0.022, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.46, 0.045]} />
          <meshStandardMaterial color="#4e677a" roughness={0.85} />
        </mesh>
      )}

      {/* Subtle curbs on edges bordering non-road cells */}
      {!north && (
        <mesh position={[0, 0.03, -0.47]} receiveShadow>
          <boxGeometry args={[0.98, 0.03, 0.05]} />
          <meshStandardMaterial color="#344657" roughness={0.95} />
        </mesh>
      )}
      {!south && (
        <mesh position={[0, 0.03, 0.47]} receiveShadow>
          <boxGeometry args={[0.98, 0.03, 0.05]} />
          <meshStandardMaterial color="#344657" roughness={0.95} />
        </mesh>
      )}
      {!west && (
        <mesh position={[-0.47, 0.03, 0]} receiveShadow>
          <boxGeometry args={[0.05, 0.03, 0.98]} />
          <meshStandardMaterial color="#344657" roughness={0.95} />
        </mesh>
      )}
      {!east && (
        <mesh position={[0.47, 0.03, 0]} receiveShadow>
          <boxGeometry args={[0.05, 0.03, 0.98]} />
          <meshStandardMaterial color="#344657" roughness={0.95} />
        </mesh>
      )}
    </group>
  )
}

function WaterCell({
  position,
  x,
  y,
  terrainMap,
}: {
  position: [number, number, number]
  x: number
  y: number
  terrainMap: Record<string, number>
}) {
  const matRef = useRef<MeshStandardMaterial | null>(null)
  const phase = cellHash(x, y, 21) * Math.PI * 2

  useFrame(({ clock }) => {
    if (!matRef.current) return
    matRef.current.opacity =
      0.8 + Math.sin(clock.elapsedTime * 1.4 + phase) * 0.07
  })

  const northWater = terrainMap[`${x}-${y - 1}`] === 2
  const southWater = terrainMap[`${x}-${y + 1}`] === 2
  const westWater = terrainMap[`${x - 1}-${y}`] === 2
  const eastWater = terrainMap[`${x + 1}-${y}`] === 2

  return (
    <group position={position}>
      {/* Deep water bed */}
      <mesh position={[0, 0.015, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[1, 1]} />
        <meshStandardMaterial color="#0b3a52" roughness={1} />
      </mesh>

      {/* Animated water surface */}
      <mesh position={[0, 0.055, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[0.98, 0.98]} />
        <meshStandardMaterial
          ref={matRef}
          color="#176b91"
          roughness={0.22}
          metalness={0.28}
          transparent
          opacity={0.85}
        />
      </mesh>

      {/* Shoreline foam strips along non-water edges */}
      {!northWater && (
        <mesh position={[0, 0.058, -0.46]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.98, 0.07]} />
          <meshStandardMaterial color="#5ea8c7" transparent opacity={0.45} />
        </mesh>
      )}
      {!southWater && (
        <mesh position={[0, 0.058, 0.46]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.98, 0.07]} />
          <meshStandardMaterial color="#5ea8c7" transparent opacity={0.45} />
        </mesh>
      )}
      {!westWater && (
        <mesh position={[-0.46, 0.058, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.07, 0.98]} />
          <meshStandardMaterial color="#5ea8c7" transparent opacity={0.45} />
        </mesh>
      )}
      {!eastWater && (
        <mesh position={[0.46, 0.058, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.07, 0.98]} />
          <meshStandardMaterial color="#5ea8c7" transparent opacity={0.45} />
        </mesh>
      )}
    </group>
  )
}

function RubbleCluster({
  x,
  y,
}: {
  x: number
  y: number
}) {
  const pieces = [
    {
      pos: [
        (cellHash(x, y, 31) - 0.5) * 0.42,
        0.18 + cellHash(x, y, 32) * 0.08,
        (cellHash(x, y, 33) - 0.5) * 0.42,
      ] as [number, number, number],
      rot: [
        cellHash(x, y, 34) * 1.4,
        cellHash(x, y, 35) * 3.1,
        cellHash(x, y, 36) * 1.4,
      ] as [number, number, number],
      radius: 0.2 + cellHash(x, y, 37) * 0.09,
      color: '#a97852',
    },
    {
      pos: [
        (cellHash(x, y, 41) - 0.5) * 0.52,
        0.12 + cellHash(x, y, 42) * 0.06,
        (cellHash(x, y, 43) - 0.5) * 0.52,
      ] as [number, number, number],
      rot: [
        cellHash(x, y, 44) * 1.4,
        cellHash(x, y, 45) * 3.1,
        cellHash(x, y, 46) * 1.4,
      ] as [number, number, number],
      radius: 0.13 + cellHash(x, y, 47) * 0.06,
      color: '#7c6555',
    },
    {
      pos: [
        (cellHash(x, y, 51) - 0.5) * 0.56,
        0.09,
        (cellHash(x, y, 52) - 0.5) * 0.56,
      ] as [number, number, number],
      rot: [
        cellHash(x, y, 53) * 1.2,
        cellHash(x, y, 54) * 3.1,
        cellHash(x, y, 55) * 1.2,
      ] as [number, number, number],
      radius: 0.1 + cellHash(x, y, 56) * 0.05,
      color: '#635c56',
    },
  ]

  return (
    <>
      {pieces.map((piece, idx) => (
        <mesh
          key={idx}
          position={piece.pos}
          rotation={piece.rot}
          castShadow
          receiveShadow
        >
          <dodecahedronGeometry args={[piece.radius, 0]} />
          <meshStandardMaterial color={piece.color} roughness={1} />
        </mesh>
      ))}
    </>
  )
}

function TerrainCellModel({
  cell,
  offsetX,
  offsetZ,
  terrainMap,
}: {
  cell: TerrainCell
  offsetX: number
  offsetZ: number
  terrainMap: Record<string, number>
}) {
  const position: [number, number, number] = [
    cell.x - offsetX,
    0,
    cell.y - offsetZ,
  ]

  const color = terrainColors[cell.terrain] ?? terrainColors[0]

  if (cell.terrain === 0) {
    return (
      <RoadCell
        position={position}
        x={cell.x}
        y={cell.y}
        terrainMap={terrainMap}
      />
    )
  }

  if (cell.terrain === 1) {
    return (
      <group position={position}>
        <mesh
          position={[0, 0.025, 0]}
          rotation={[-Math.PI / 2, 0, 0]}
          receiveShadow
        >
          <planeGeometry args={[1, 1]} />
          <meshStandardMaterial color="#202d39" />
        </mesh>

        <Building
          position={[0, 0, 0]}
          height={getBuildingHeight(cell.x, cell.y)}
          x={cell.x}
          y={cell.y}
        />
      </group>
    )
  }

  if (cell.terrain === 3) {
    return (
      <group position={position}>
        <mesh
          position={[0, 0.035, 0]}
          rotation={[-Math.PI / 2, 0, 0]}
          receiveShadow
        >
          <planeGeometry args={[1, 1]} />
          <meshStandardMaterial color={color} roughness={0.98} />
        </mesh>

        <RubbleCluster x={cell.x} y={cell.y} />
      </group>
    )
  }

  if (cell.terrain === 4) {
    return (
      <group position={position}>
        {/* Base landing pad */}
        <mesh
          position={[0, 0.02, 0]}
          rotation={[-Math.PI / 2, 0, 0]}
          receiveShadow
        >
          <planeGeometry args={[0.96, 0.96]} />
          <meshStandardMaterial color="#1a2b29" roughness={0.92} />
        </mesh>

        {/* Painted helipad circle */}
        <mesh position={[0, 0.036, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.28, 0.35, 24]} />
          <meshStandardMaterial
            color="#36d6a0"
            emissive="#147a5c"
            emissiveIntensity={0.65}
            roughness={0.5}
          />
        </mesh>

        {/* Helipad cross markings */}
        <mesh position={[0, 0.038, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.32, 0.08]} />
          <meshStandardMaterial
            color="#36d6a0"
            emissive="#147a5c"
            emissiveIntensity={0.75}
            roughness={0.5}
          />
        </mesh>
        <mesh position={[0, 0.038, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.08, 0.32]} />
          <meshStandardMaterial
            color="#36d6a0"
            emissive="#147a5c"
            emissiveIntensity={0.75}
            roughness={0.5}
          />
        </mesh>

        {/* Corner bollards */}
        {[
          [-0.38, -0.38],
          [0.38, -0.38],
          [-0.38, 0.38],
          [0.38, 0.38],
        ].map(([bx, bz], i) => (
          <group key={i} position={[bx, 0, bz]}>
            <mesh position={[0, 0.07, 0]}>
              <cylinderGeometry args={[0.032, 0.036, 0.1, 8]} />
              <meshStandardMaterial color="#2a3936" roughness={0.7} metalness={0.4} />
            </mesh>
            <mesh position={[0, 0.13, 0]}>
              <cylinderGeometry args={[0.034, 0.034, 0.025, 8]} />
              <meshStandardMaterial
                color="#36d6a0"
                emissive="#147a5c"
                emissiveIntensity={0.75}
              />
            </mesh>
          </group>
        ))}
      </group>
    )
  }

  if (cell.terrain === 5) {
    return (
      <group position={position}>
        {/* High-contrast base concrete pad */}
        <mesh
          position={[0, 0.02, 0]}
          rotation={[-Math.PI / 2, 0, 0]}
          receiveShadow
        >
          <planeGeometry args={[0.98, 0.98]} />
          <meshStandardMaterial color="#343b42" roughness={0.9} />
        </mesh>

        {/* Bold amber safety perimeter stripes */}
        <mesh position={[0, 0.036, 0.43]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.92, 0.075]} />
          <meshStandardMaterial
            color="#f5b942"
            emissive="#7a500d"
            emissiveIntensity={0.22}
            roughness={0.55}
          />
        </mesh>
        <mesh position={[0, 0.036, -0.43]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.92, 0.075]} />
          <meshStandardMaterial
            color="#f5b942"
            emissive="#7a500d"
            emissiveIntensity={0.22}
            roughness={0.55}
          />
        </mesh>

        {/* Tall corner canopy support posts */}
        {[
          [-0.4, -0.36],
          [0.4, -0.36],
          [-0.4, 0.36],
          [0.4, 0.36],
        ].map(([px, pz], i) => (
          <mesh key={i} position={[px, 0.41, pz]}>
            <cylinderGeometry args={[0.034, 0.038, 0.78, 8]} />
            <meshStandardMaterial color="#4b5563" roughness={0.6} metalness={0.45} />
          </mesh>
        ))}

        {/* High-visibility shelter canopy roof */}
        <mesh position={[0, 0.82, 0]} castShadow receiveShadow>
          <boxGeometry args={[0.9, 0.08, 0.82]} />
          <meshStandardMaterial color="#9aaab8" roughness={0.55} metalness={0.25} />
        </mesh>

        {/* Distinct raised roof ridge cap */}
        <mesh position={[0, 0.89, 0]} castShadow>
          <boxGeometry args={[0.84, 0.07, 0.38]} />
          <meshStandardMaterial color="#7b8c9a" roughness={0.6} metalness={0.3} />
        </mesh>

        {/* Bold amber/yellow structural roof fascia trim */}
        <mesh position={[0, 0.82, 0.415]}>
          <boxGeometry args={[0.92, 0.09, 0.03]} />
          <meshStandardMaterial
            color="#f5b942"
            emissive="#8b5c12"
            emissiveIntensity={0.28}
            roughness={0.45}
          />
        </mesh>
        <mesh position={[0, 0.82, -0.415]}>
          <boxGeometry args={[0.92, 0.09, 0.03]} />
          <meshStandardMaterial
            color="#f5b942"
            emissive="#8b5c12"
            emissiveIntensity={0.28}
            roughness={0.45}
          />
        </mesh>
        <mesh position={[0.455, 0.82, 0]}>
          <boxGeometry args={[0.03, 0.09, 0.84]} />
          <meshStandardMaterial
            color="#f5b942"
            emissive="#8b5c12"
            emissiveIntensity={0.28}
            roughness={0.45}
          />
        </mesh>
        <mesh position={[-0.455, 0.82, 0]}>
          <boxGeometry args={[0.03, 0.09, 0.84]} />
          <meshStandardMaterial
            color="#f5b942"
            emissive="#8b5c12"
            emissiveIntensity={0.28}
            roughness={0.45}
          />
        </mesh>

        {/* Two clearly separated cargo containers near the front/open side */}
        {/* Left container: industrial amber/orange */}
        <mesh position={[-0.26, 0.2, 0.22]}>
          <boxGeometry args={[0.28, 0.36, 0.44]} />
          <meshStandardMaterial color="#f09a1e" roughness={0.55} metalness={0.18} />
        </mesh>
        {/* Right container: contrasting steel-blue */}
        <mesh position={[0.26, 0.18, 0.22]}>
          <boxGeometry args={[0.28, 0.32, 0.44]} />
          <meshStandardMaterial color="#5d9bc4" roughness={0.55} metalness={0.2} />
        </mesh>
        {/* Amber front stripe on right container */}
        <mesh position={[0.26, 0.2, 0.445]}>
          <planeGeometry args={[0.22, 0.055]} />
          <meshStandardMaterial color="#f5b942" roughness={0.5} />
        </mesh>

        {/* Tall prominent vertical beacon mast */}
        <mesh position={[0.36, 1.2, 0.32]}>
          <cylinderGeometry args={[0.028, 0.034, 0.76, 8]} />
          <meshStandardMaterial color="#586370" roughness={0.55} metalness={0.55} />
        </mesh>
        {/* Large high-visibility emissive amber beacon head (no point light) */}
        <mesh position={[0.36, 1.62, 0.32]}>
          <cylinderGeometry args={[0.105, 0.115, 0.18, 12]} />
          <meshStandardMaterial
            color="#ffca4b"
            emissive="#c47a08"
            emissiveIntensity={1.25}
            roughness={0.3}
          />
        </mesh>
      </group>
    )
  }

  if (cell.terrain === 2) {
    return (
      <WaterCell
        position={position}
        x={cell.x}
        y={cell.y}
        terrainMap={terrainMap}
      />
    )
  }

  return null
}

function AgentModel({
  agent,
  offsetX,
  offsetZ,
}: {
  agent: AgentSnapshot
  offsetX: number
  offsetZ: number
}) {
  const groupRef = useRef<Group | null>(null)
  const initializedRef = useRef(false)
  const aerial = agent.role === 'drone'
  const isSupply = agent.role === 'supply_unit'
  const disabled = agent.status === 'disabled'
  const color = disabled ? '#64748b' : getAgentColor(agent)
  const chassisColor = disabled ? '#4b5563' : '#1f2937'
  const wheelColor = disabled ? '#475569' : '#111827'
  const emissiveIntensity = disabled ? 0.05 : 0.45

  const hasPosition = Boolean(agent.position)
  const targetX = agent.position ? agent.position[0] - offsetX : 0
  const targetY = aerial ? 1.3 : 0.55
  const targetZ = agent.position ? agent.position[1] - offsetZ : 0

  useFrame((_, delta) => {
    const group = groupRef.current
    if (!group || !hasPosition) return

    if (!initializedRef.current) {
      group.position.set(targetX, targetY, targetZ)
      initializedRef.current = true
      return
    }

    const dx = targetX - group.position.x
    const dy = targetY - group.position.y
    const dz = targetZ - group.position.z
    const distSq = dx * dx + dy * dy + dz * dz

    if (distSq > 16) {
      group.position.set(targetX, targetY, targetZ)
      return
    }

    const dt = Math.min(delta, 0.1)
    const factor = 1 - Math.exp(-6 * dt)

    group.position.x = Math.abs(dx) < 0.002 ? targetX : group.position.x + dx * factor
    group.position.y = Math.abs(dy) < 0.002 ? targetY : group.position.y + dy * factor
    group.position.z = Math.abs(dz) < 0.002 ? targetZ : group.position.z + dz * factor
  })

  if (!agent.position) return null

  return (
    <group ref={groupRef} position={[targetX, targetY, targetZ]}>
      {aerial ? (
        <group>
          {/* Central fuselage */}
          <mesh castShadow>
            <boxGeometry args={[0.26, 0.12, 0.34]} />
            <meshStandardMaterial
              color={color}
              emissive={color}
              emissiveIntensity={emissiveIntensity}
              metalness={0.35}
              roughness={0.35}
            />
          </mesh>

          {/* Four thin crossed rotor arms */}
          <mesh rotation={[0, Math.PI / 4, 0]}>
            <boxGeometry args={[0.76, 0.03, 0.045]} />
            <meshStandardMaterial color={chassisColor} roughness={0.5} metalness={0.4} />
          </mesh>
          <mesh rotation={[0, -Math.PI / 4, 0]}>
            <boxGeometry args={[0.76, 0.03, 0.045]} />
            <meshStandardMaterial color={chassisColor} roughness={0.5} metalness={0.4} />
          </mesh>

          {/* Four rotor hubs & discs */}
          {[
            [-0.27, -0.27],
            [0.27, -0.27],
            [-0.27, 0.27],
            [0.27, 0.27],
          ].map(([rx, rz], i) => (
            <group key={i} position={[rx, 0.035, rz]}>
              <mesh>
                <cylinderGeometry args={[0.04, 0.04, 0.04, 8]} />
                <meshStandardMaterial
                  color={color}
                  emissive={color}
                  emissiveIntensity={emissiveIntensity}
                />
              </mesh>
              <mesh position={[0, 0.025, 0]}>
                <cylinderGeometry args={[0.16, 0.16, 0.012, 12]} />
                <meshStandardMaterial
                  color={color}
                  emissive={color}
                  emissiveIntensity={disabled ? 0.03 : 0.3}
                  transparent
                  opacity={disabled ? 0.25 : 0.45}
                />
              </mesh>
            </group>
          ))}
        </group>
      ) : (
        <group position={[0, -0.28, 0]}>
          {/* Low chassis */}
          <mesh position={[0, 0, 0]} castShadow>
            <boxGeometry args={[0.48, 0.14, 0.62]} />
            <meshStandardMaterial
              color={chassisColor}
              metalness={0.4}
              roughness={0.6}
            />
          </mesh>

          {/* Wheels */}
          {[
            [-0.26, -0.18],
            [0.26, -0.18],
            [-0.26, 0.18],
            [0.26, 0.18],
          ].map(([wx, wz], i) => (
            <mesh key={i} position={[wx, -0.04, wz]} rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[0.1, 0.1, 0.08, 10]} />
              <meshStandardMaterial color={wheelColor} roughness={0.9} />
            </mesh>
          ))}

          {isSupply ? (
            <>
              {/* Supply vehicle forward cab */}
              <mesh position={[0, 0.17, 0.18]} castShadow>
                <boxGeometry args={[0.42, 0.22, 0.22]} />
                <meshStandardMaterial
                  color={color}
                  emissive={color}
                  emissiveIntensity={emissiveIntensity}
                  metalness={0.3}
                  roughness={0.4}
                />
              </mesh>
              {/* Supply vehicle rear cargo module */}
              <mesh position={[0, 0.2, -0.12]} castShadow>
                <boxGeometry args={[0.46, 0.28, 0.34]} />
                <meshStandardMaterial
                  color={color}
                  emissive={color}
                  emissiveIntensity={disabled ? 0.04 : 0.28}
                  metalness={0.25}
                  roughness={0.5}
                />
              </mesh>
            </>
          ) : (
            <>
              {/* Rescue robot upper body / sensor module */}
              <mesh position={[0, 0.16, 0.04]} castShadow>
                <boxGeometry args={[0.4, 0.2, 0.44]} />
                <meshStandardMaterial
                  color={color}
                  emissive={color}
                  emissiveIntensity={emissiveIntensity}
                  metalness={0.35}
                  roughness={0.35}
                />
              </mesh>
              {/* Compact sensor turret */}
              <mesh position={[0, 0.31, 0.12]}>
                <cylinderGeometry args={[0.1, 0.12, 0.12, 8]} />
                <meshStandardMaterial
                  color={color}
                  emissive={color}
                  emissiveIntensity={disabled ? 0.05 : 0.55}
                  metalness={0.4}
                  roughness={0.3}
                />
              </mesh>
            </>
          )}
        </group>
      )}

      <mesh position={[0, -0.48, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.48, 0.58, 32]} />
        <meshBasicMaterial color={color} transparent opacity={disabled ? 0.25 : 0.8} />
      </mesh>

      {!disabled && <pointLight color={color} intensity={1.5} distance={3} />}
    </group>
  )
}

function TaskMarker({
  task,
  offsetX,
  offsetZ,
}: {
  task: TaskSnapshot
  offsetX: number
  offsetZ: number
}) {
  const completed = task.status === 'completed'
  const color = completed
    ? '#36d6a0'
    : task.priority === 4
      ? '#ff5e63'
      : task.priority === 3
        ? '#a78bfa'
        : '#f5b942'

  const position: [number, number, number] = [
    task.location[0] - offsetX,
    0.16,
    task.location[1] - offsetZ,
  ]

  return (
    <group position={position}>
      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.28, 0.39, 32]} />
        <meshBasicMaterial color={color} transparent opacity={completed ? 0.35 : 0.95} />
      </mesh>

      <mesh position={[0, 0.38, 0]}>
        <cylinderGeometry args={[0.035, 0.035, 0.55, 8]} />
        <meshStandardMaterial
          color={color}
          emissive={color}
          emissiveIntensity={completed ? 0.1 : 0.8}
        />
      </mesh>

      {!completed && (
        <pointLight
          position={[0, 0.6, 0]}
          color={color}
          intensity={0.8}
          distance={2}
        />
      )}
    </group>
  )
}

function DisasterWorld({
  agents,
  tasks,
  terrain,
}: {
  agents: AgentSnapshot[]
  tasks: TaskSnapshot[]
  terrain: TerrainSnapshot | null
}) {
  const worldWidth = terrain?.width ?? 20
  const worldHeight = terrain?.height ?? 20
  const offsetX = (worldWidth - 1) / 2
  const offsetZ = (worldHeight - 1) / 2
  const terrainMap = useMemo(() => {
    const map: Record<string, number> = {}
    if (terrain) {
      for (const cell of terrain.cells) {
        map[`${cell.x}-${cell.y}`] = cell.terrain
      }
    }
    return map
  }, [terrain])

  return (
    <Canvas
      shadows
      camera={{ position: [11, 11, 13], fov: 38 }}
      dpr={[1, 1.5]}
    >
      <color attach="background" args={['#0b1420']} />
      <fog attach="fog" args={['#0b1420', 18, 34]} />

      <hemisphereLight args={['#7ca1c4', '#1d2630', 0.65]} />
      <directionalLight
        position={[10, 14, 7]}
        intensity={1.85}
        castShadow
        shadow-mapSize={[2048, 2048]}
      />
      <directionalLight position={[-10, 8, -8]} intensity={0.45} />

      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[worldWidth, worldHeight]} />
        <meshStandardMaterial color="#172633" roughness={1} />
      </mesh>

      <Grid
        position={[0, 0.015, 0]}
        args={[worldWidth, worldHeight]}
        cellSize={1}
        cellThickness={0.35}
        cellColor="#243847"
        sectionSize={4}
        sectionThickness={0.55}
        sectionColor="#314b5f"
        fadeDistance={24}
        infiniteGrid={false}
      />

      {terrain?.cells.map((cell) => (
        <TerrainCellModel
          key={`${cell.x}-${cell.y}`}
          cell={cell}
          offsetX={offsetX}
          offsetZ={offsetZ}
          terrainMap={terrainMap}
        />
      ))}

      {tasks.map((task) => (
        <TaskMarker
          key={task.task_id}
          task={task}
          offsetX={offsetX}
          offsetZ={offsetZ}
        />
      ))}

      {agents.map((agent) => (
        <AgentModel
          key={agent.agent_id}
          agent={agent}
          offsetX={offsetX}
          offsetZ={offsetZ}
        />
      ))}

      <OrbitControls
        makeDefault
        minDistance={7}
        maxDistance={25}
        maxPolarAngle={Math.PI / 2.05}
      />
    </Canvas>
  )
}

function App() {
  const [snapshot, setSnapshot] = useState<SimulationSnapshot | null>(null)
  const [metrics, setMetrics] = useState<SimulationMetrics | null>(null)
  const [terrain, setTerrain] = useState<TerrainSnapshot | null>(null)
  const [connected, setConnected] = useState(false)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const inFlight = useRef(false)
  const metricsRequestId = useRef(0)

  const refreshState = useCallback(async () => {
    try {
      const state = await getSimulationState()
      setSnapshot(state)
      setConnected(true)
      setError('')
      return state
    } catch {
      setConnected(false)
      setError('Cannot communicate with the SwarmOS backend.')
      return null
    }
  }, [])

  const refreshMetrics = useCallback(async () => {
    const requestId = ++metricsRequestId.current
    try {
      const metricsData = await getSimulationMetrics()
      if (requestId !== metricsRequestId.current) return null
      setMetrics(metricsData)
      return metricsData
    } catch {
      if (requestId !== metricsRequestId.current) return null
      setMetrics(null)
      return null
    }
  }, [])

  const refreshTerrain = useCallback(async () => {
    try {
      const terrainData = await getSimulationTerrain()
      setTerrain(terrainData)
      return terrainData
    } catch {
      setError('Could not load terrain data from the backend.')
      return null
    }
  }, [])

  useEffect(() => {
    let mounted = true

    Promise.all([
      getSimulationState(),
      getSimulationTerrain(),
    ])
      .then(([state, terrainData]) => {
        if (!mounted) return

        setSnapshot(state)
        setTerrain(terrainData)
        setConnected(true)
        setError('')
        void refreshMetrics()
      })
      .catch(() => {
        if (!mounted) return

        setConnected(false)
        setError('Backend connection failed. Check the API server.')
      })
      .finally(() => {
        if (mounted) setLoading(false)
      })

    return () => {
      mounted = false
    }
  }, [refreshMetrics])

  useEffect(() => {
    if (!snapshot?.is_running) return

    const interval = window.setInterval(async () => {
      if (inFlight.current) return

      inFlight.current = true

      try {
        const state = await stepSimulation()
        setSnapshot(state)
        setConnected(true)
        setError('')
        void refreshMetrics()
      } catch {
        setConnected(false)
        setError('Simulation update failed. Check the backend connection.')
      } finally {
        inFlight.current = false
      }
    }, 2500)

    return () => window.clearInterval(interval)
  }, [snapshot?.is_running, refreshMetrics])

  const performAction = async (action: () => Promise<unknown>) => {
    if (busy) return

    setBusy(true)
    setError('')

    try {
      await action()
      await refreshState()
      await refreshMetrics()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Operation failed.')
    } finally {
      setBusy(false)
    }
  }

  const loadScenario = async () => {
    if (busy) return

    setBusy(true)
    setError('')

    try {
      const current = await getSimulationState()

      if (current.is_running) {
        throw new Error('Pause the simulation before loading a scenario.')
      }

      if (current.agents.length > 0 || current.tasks.length > 0) {
        throw new Error('Reset the simulation before loading sample data.')
      }

      await createAgent({
        agent_id: 'DR-01',
        role: 'drone',
        x: 2,
        y: 2,
        battery: 87,
      })

      await createAgent({
        agent_id: 'RR-02',
        role: 'rescue_robot',
        x: 5,
        y: 5,
        battery: 64,
      })

      await createAgent({
        agent_id: 'SU-03',
        role: 'supply_unit',
        x: 8,
        y: 3,
        battery: 92,
      })

      await createTask({
        task_id: 'MS-01',
        task_type: 'search',
        priority: 4,
        x: 12,
        y: 12,
      })

      await createTask({
        task_id: 'MS-02',
        task_type: 'rescue',
        priority: 3,
        x: 14,
        y: 4,
      })

      await createTask({
        task_id: 'MS-03',
        task_type: 'supply_delivery',
        priority: 2,
        x: 3,
        y: 14,
      })

      await refreshState()
      await refreshMetrics()
      await refreshTerrain()
    } catch (err) {
      await refreshState()
      await refreshMetrics()

      setError(
        err instanceof Error
          ? err.message
          : 'Could not load the sample scenario.',
      )
    } finally {
      setBusy(false)
    }
  }

  const agents = snapshot?.agents ?? []
  const tasks = snapshot?.tasks ?? []

  const activeAgents = agents.filter(
    (agent) => agent.status !== 'disabled',
  )

  const activeTasks = tasks.filter((task) =>
    ['pending', 'assigned', 'in_progress'].includes(task.status),
  )

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Shield size={23} />
          </div>

          <div>
            <h1>SwarmOS</h1>
            <span>RESCUE INTELLIGENCE</span>
          </div>
        </div>

        <div className="sidebar-label">COMMAND</div>

        <nav className="navigation">
          <a className="nav-item active" href="#overview">
            <Activity size={18} /> Overview
          </a>

          <a className="nav-item" href="#world">
            <Map size={18} /> Disaster world
          </a>

          <a className="nav-item" href="#agents">
            <Bot size={18} /> Agent fleet
          </a>

          <a className="nav-item" href="#missions">
            <Crosshair size={18} /> Missions
          </a>
        </nav>

        <div className="sidebar-label system-label">SYSTEM</div>

        <div className="system-status">
          <span className={`status-dot ${connected ? '' : 'warning'}`} />

          {connected ? 'Backend connected' : 'Backend disconnected'}

          <span className="system-caption">
            {connected ? 'Live API connection' : 'Waiting for connection'}
          </span>
        </div>

        <div className="sidebar-bottom">
          <div className="sidebar-bottom-icon">
            <Radio size={17} />
          </div>

          <div>
            <strong>Swarm coordination</strong>
            <span>Collective intelligence</span>
          </div>
        </div>
      </aside>

      <section className="main-content" id="overview">
        <header className="topbar">
          <div>
            <div className="breadcrumb">COMMAND CENTER / OVERVIEW</div>
            <h2>Disaster Response Operations</h2>
          </div>

          <div className="topbar-right">
            <div className="connection-pill">
              <span className={`status-dot ${connected ? '' : 'warning'}`} />
              {connected ? 'API CONNECTED' : 'DISCONNECTED'}
            </div>

            <div className="operator">
              <div className="operator-avatar">SO</div>
              <span>Operator</span>
            </div>
          </div>
        </header>

        <div className="dashboard-content">
          <div className="welcome-row">
            <div>
              <div className="eyebrow">LIVE SIMULATION ENVIRONMENT</div>
              <h3>Operational overview</h3>
              <p>
                Monitor autonomous rescue coordination and mission status.
              </p>
            </div>

            <div className="simulation-tag">
              <span
                className={`status-dot ${
                  snapshot?.is_running ? '' : 'warning'
                }`}
              />

              {snapshot?.is_running
                ? 'SIMULATION RUNNING'
                : 'SIMULATION PAUSED'}
            </div>
          </div>

          {error && (
            <div
              role="alert"
              style={{
                padding: '12px 16px',
                marginBottom: 16,
                border: '1px solid #9d514c',
                borderRadius: 8,
                color: '#ffb4aa',
                background: 'rgba(157, 81, 76, 0.12)',
                fontSize: 13,
              }}
            >
              <AlertTriangle
                size={15}
                style={{
                  verticalAlign: 'middle',
                  marginRight: 8,
                }}
              />

              {error}
            </div>
          )}

          <section
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              gap: 10,
              margin: '12px 0 6px',
            }}
          >
            <button
              disabled={busy || !connected || snapshot?.is_running}
              onClick={() => void performAction(startSimulation)}
              style={controlStyle}
            >
              <Play size={15} /> Start
            </button>

            <button
              disabled={busy || !connected || !snapshot?.is_running}
              onClick={() => void performAction(pauseSimulation)}
              style={controlStyle}
            >
              <Pause size={15} /> Pause
            </button>

            <button
              disabled={busy || !connected || snapshot?.is_running}
              onClick={() => void performAction(stepSimulation)}
              style={controlStyle}
            >
              <SkipForward size={15} /> Step
            </button>

            <button
              disabled={busy || !connected}
              onClick={() => void performAction(resetSimulation)}
              style={controlStyle}
            >
              <RotateCcw size={15} /> Reset
            </button>

            <button
              disabled={busy || !connected || snapshot?.is_running}
              onClick={() => void loadScenario()}
              style={controlStyle}
            >
              <Plus size={15} /> Load sample scenario
            </button>
          </section>

          <section className="metrics-grid">
            <article className="metric-card">
              <div className="metric-top">
                <span>Active agents</span>
                <Bot size={18} />
              </div>

              <strong>
                {activeAgents.length.toString().padStart(2, '0')}
                {' '}
                <small>
                  / {agents.length.toString().padStart(2, '0')}
                </small>
              </strong>

              <span className="metric-foot">
                Backend registered units
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Active missions</span>
                <Crosshair size={18} />
              </div>

              <strong>
                {activeTasks.length.toString().padStart(2, '0')}
              </strong>

              <span className="metric-foot">
                Pending and active tasks
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>API connection</span>
                <Wifi size={18} />
              </div>

              <strong className={connected ? '' : 'metric-warning'}>
                {connected ? 'ONLINE' : 'OFFLINE'}
              </strong>

              <span className="metric-foot">
                Backend connectivity
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Simulation tick</span>
                <Gauge size={18} />
              </div>

              <strong>
                {(snapshot?.tick ?? 0).toString().padStart(3, '0')}
              </strong>

              <span className="metric-foot">
                Backend simulation clock
              </span>
            </article>
          </section>

          <section
            className="analytics-metrics-grid"
            aria-label="Analytical evaluation metrics"
          >
            <article className="metric-card">
              <div className="metric-top">
                <span>Task completion rate</span>
                <Activity size={18} />
              </div>

              <strong>{formatPercent(metrics?.completion_rate)}</strong>

              <span className="metric-foot">
                Completed of total tasks
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Priority-weighted completion</span>
                <Shield size={18} />
              </div>

              <strong>
                {formatPercent(metrics?.priority_weighted_completion_rate)}
              </strong>

              <span className="metric-foot">
                Weighted by task priority
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Mean response time</span>
                <Gauge size={18} />
              </div>

              <strong>
                {formatTicks(metrics?.mean_response_time_started)}
              </strong>

              <span className="metric-foot">
                Started tasks only
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Total energy spent</span>
                <Radio size={18} />
              </div>

              <strong>{formatNumber(metrics?.total_energy_spent, 2)}</strong>

              <span className="metric-foot">
                Cumulative agent energy
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Workload fairness</span>
                <Signal size={18} />
              </div>

              <strong>{formatNumber(metrics?.agent_fairness_jain, 3)}</strong>

              <span className="metric-foot">
                Jain index (completed-work distribution)
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Messages delivered</span>
                <Radio size={18} />
              </div>

              <strong>{formatNumber(metrics?.messages_delivered, 0)}</strong>

              <span className="metric-foot">
                Successfully delivered communication messages
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Messages per completed task</span>
                <Activity size={18} />
              </div>

              <strong>
                {formatNumber(metrics?.messages_per_completed_task, 2)}
              </strong>

              <span className="metric-foot">
                Average delivered messages per completed task
              </span>
            </article>
          </section>

          <section className="world-section" id="world">
            <div className="section-heading">
              <div>
                <div className="eyebrow">SPATIAL INTELLIGENCE</div>
                <h3>Disaster world</h3>
              </div>

              <div className="world-actions">
                <span className="world-coordinate">
                  GRID: {terrain?.width ?? 20} x {terrain?.height ?? 20}
                </span>

                <span className="live-indicator">
                  <span
                    className={`status-dot ${
                      connected ? '' : 'warning'
                    }`}
                  />

                  {connected ? 'LIVE DATA' : 'OFFLINE'}
                </span>
              </div>
            </div>

            <div className="world-container">
              <DisasterWorld
                agents={agents}
                tasks={tasks}
                terrain={terrain}
              />

              <div className="world-overlay world-overlay-top">
                <span>
                  <span
                    className={`status-dot ${
                      terrain ? '' : 'warning'
                    }`}
                  />

                  {terrain
                    ? 'BACKEND TERRAIN LOADED'
                    : 'LOADING BACKEND TERRAIN'}
                </span>

                <span>3D ENVIRONMENT</span>
              </div>

              <div className="world-overlay world-overlay-bottom">
                <div className="legend-item">
                  <i className="legend-drone" /> Drone
                </div>

                <div className="legend-item">
                  <i className="legend-rescue" /> Rescue
                </div>

                <div className="legend-item">
                  <i className="legend-supply" /> Supply
                </div>

                <div className="legend-item">
                  <i className="legend-building" /> Structure
                </div>

                <div className="legend-item">
                  <i
                    style={{
                      display: 'inline-block',
                      width: 9,
                      height: 9,
                      borderRadius: '50%',
                      background: '#176b91',
                      marginRight: 5,
                    }}
                  />
                  Water
                </div>

                <div className="legend-item">
                  <i
                    style={{
                      display: 'inline-block',
                      width: 9,
                      height: 9,
                      borderRadius: '50%',
                      background: '#ff5e63',
                      marginRight: 5,
                    }}
                  />
                  Mission
                </div>
              </div>

              <div className="map-hint">
                Drag to rotate - Scroll to zoom
              </div>
            </div>
          </section>

          <section className="lower-grid">
            <article className="panel" id="agents">
              <div className="panel-heading">
                <div>
                  <div className="eyebrow">AUTONOMOUS FLEET</div>
                  <h3>Agent units</h3>
                </div>

                <span className="count-badge">
                  {agents.length.toString().padStart(2, '0')} UNITS
                </span>
              </div>

              <div className="agent-list">
                {agents.length === 0 ? (
                  <p className="metric-foot">
                    {loading
                      ? 'Loading agents...'
                      : 'No agents registered. Load a sample scenario to begin.'}
                  </p>
                ) : (
                  agents.map((agent) => (
                    <div className="agent-row" key={agent.agent_id}>
                      <div
                        className="agent-icon"
                        style={{ color: getAgentColor(agent) }}
                      >
                        {agent.role === 'drone' ? (
                          <Drone size={19} />
                        ) : agent.role === 'rescue_robot' ? (
                          <Bot size={19} />
                        ) : (
                          <Truck size={19} />
                        )}
                      </div>

                      <div className="agent-info">
                        <strong>{getAgentName(agent)}</strong>
                        <span>
                          {agent.agent_id} - {getAgentDescription(agent)}
                        </span>
                      </div>

                      <div className="agent-battery">
                        <span>{Math.round(agent.battery)}%</span>

                        <div className="battery-track">
                          <i style={{ width: `${agent.battery}%` }} />
                        </div>
                      </div>

                      <span className="agent-status">
                        {formatStatus(agent.status)}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </article>

            <article className="panel" id="missions">
              <div className="panel-heading">
                <div>
                  <div className="eyebrow">MISSION CONTROL</div>
                  <h3>Task activity</h3>
                </div>

                <span className="count-badge">
                  {tasks.length.toString().padStart(2, '0')} TASKS
                </span>
              </div>

              <div className="mission-list">
                {tasks.length === 0 ? (
                  <p className="metric-foot">
                    No tasks registered.
                  </p>
                ) : (
                  tasks.map((task) => (
                    <div className="mission-row" key={task.task_id}>
                      <div
                        className={`mission-icon ${
                          task.priority === 4
                            ? 'danger'
                            : task.priority === 3
                              ? 'purple'
                              : 'amber'
                        }`}
                      >
                        {task.task_type === 'search' ? (
                          <AlertTriangle size={17} />
                        ) : task.task_type === 'rescue' ? (
                          <Crosshair size={17} />
                        ) : (
                          <Boxes size={17} />
                        )}
                      </div>

                      <div className="mission-info">
                        <strong>
                          {formatStatus(task.task_type)} operation
                        </strong>

                        <span>
                          Priority: {getPriority(task.priority)} -{' '}
                          {task.assigned_agent_id ?? 'Unassigned'}
                        </span>
                      </div>

                      <span className="mission-state active-state">
                        {formatStatus(task.status)}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </article>
          </section>

          <footer className="dashboard-footer">
            <span>
              SwarmOS - Collective Intelligence. Autonomous Coordination.
            </span>

            <span>
              <Signal size={13} />
              {connected ? 'LIVE BACKEND DATA' : 'BACKEND DISCONNECTED'}
            </span>
          </footer>
        </div>
      </section>
    </main>
  )
}

const controlStyle = {
  display: 'inline-flex',
  alignItems: 'center',
  gap: 7,
  padding: '10px 14px',
  border: '1px solid #345064',
  borderRadius: 7,
  background: '#172633',
  color: '#dce8f0',
  fontSize: 12,
  fontWeight: 600,
  cursor: 'pointer',
  opacity: 1,
}

export default App
