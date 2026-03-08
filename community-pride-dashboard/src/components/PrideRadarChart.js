import React from 'react';
import {
  Chart as ChartJS,
  RadialLinearScale,
  PointElement,
  LineElement,
  Filler,
  Tooltip,
  Legend
} from 'chart.js';
import { Radar } from 'react-chartjs-2';

ChartJS.register(
  RadialLinearScale,
  PointElement,
  LineElement,
  Filler,
  Tooltip,
  Legend
);

export default function PrideRadarChart({ metrics, neighbourhoodName }) {
  const data = {
    labels: ['Recreation', 'Engagement', 'Accessibility', 'Greenspace'],
    datasets: [
      {
        label: `${neighbourhoodName} Scores`,
        data: [
          metrics.recreation,
          metrics.engagement,
          metrics.accessibility,
          metrics.greenspace
        ],
        backgroundColor: 'rgba(34, 197, 94, 0.2)',
        borderColor: 'rgba(34, 197, 94, 1)',
        borderWidth: 2
      }
    ]
  };

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    scales: {
      r: {
        suggestedMin: 0,
        suggestedMax: 100
      }
    }
  };

  return (
    <div className="chart-card">
      <h3>Neighbourhood Metric Profile</h3>
      <div className="chart-container">
        <Radar data={data} options={options} />
      </div>
    </div>
  );
}