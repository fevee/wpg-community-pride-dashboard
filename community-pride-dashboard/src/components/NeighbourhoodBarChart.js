import React from 'react';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  Tooltip,
  Legend
} from 'chart.js';
import { Bar } from 'react-chartjs-2';

ChartJS.register(CategoryScale, LinearScale, BarElement, Tooltip, Legend);

export default function NeighbourhoodBarChart({ comparisonData }) {
  const data = {
    labels: comparisonData.map((item) => item.name),
    datasets: [
      {
        label: 'Community Pride Index',
        data: comparisonData.map((item) => item.overall),
        backgroundColor: 'rgba(59, 130, 246, 0.7)'
      }
    ]
  };

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    scales: {
      y: {
        min: 0,
        max: 100
      }
    }
  };

  return (
    <div className="chart-card">
      <h3>Neighbourhood Comparison</h3>
      <div className="chart-container">
        <Bar data={data} options={options} />
      </div>
    </div>
  );
}