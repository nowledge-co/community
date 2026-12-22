import React from 'react'
import { createRoot } from 'react-dom/client'
import { MiniGraph, MiniGraphErrorBoundary } from '@/components/smart-feed/mini-graph'
import { ThemeProvider, useTheme } from '@/hooks/useTheme'
import type { GraphNeighborhood } from '@graph-adapter/feed-store-stub'
import './translations'

function Snapshot({ data }: { data: GraphNeighborhood }) {
  const { resolvedTheme } = useTheme()
  return <MiniGraphErrorBoundary isLight={resolvedTheme === 'light'}>
    <MiniGraph mode="selected" externalData={data} showLegend showControls className="w-full h-full" />
  </MiniGraphErrorBoundary>
}

const root = document.getElementById('nowledge-graph')
const payload = document.getElementById('nowledge-graph-data')
if (root && payload?.textContent) {
  const data: GraphNeighborhood = JSON.parse(payload.textContent)
  createRoot(root).render(<ThemeProvider><Snapshot data={data} /></ThemeProvider>)
}
