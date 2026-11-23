import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { SeasonalSustainabilityAuditSection } from '../components/SeasonalSustainabilityAuditSection';

describe('SeasonalSustainabilityAuditSection (Story 20 / Issue #87)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders the sustainability audit section container with title and ESG subtitle', async () => {
    render(<SeasonalSustainabilityAuditSection fieldId="field-01" />);

    expect(screen.getByTestId('sustainability-audit-section')).toBeInTheDocument();
    expect(screen.getByText(/Seasonal Water Efficiency & Sustainability Audit/i)).toBeInTheDocument();
    expect(screen.getByText(/Certified for ESG Compliance/i)).toBeInTheDocument();
  });

  it('renders all four core sustainability KPI cards', async () => {
    render(<SeasonalSustainabilityAuditSection fieldId="field-01" />);

    expect(screen.getByText(/Water Conserved/i)).toBeInTheDocument();
    expect(screen.getByText(/Crop Water Efficiency/i)).toBeInTheDocument();
    expect(screen.getByText(/Pumping Energy Saved/i)).toBeInTheDocument();
    expect(screen.getByText(/Carbon Offset Avoided/i)).toBeInTheDocument();
  });

  it('renders cryptographic SHA-256 integrity seal badge and agronomist verification details', async () => {
    render(<SeasonalSustainabilityAuditSection fieldId="field-01" />);

    expect(screen.getByText(/SHA-256 VERIFIED AUDIT SEAL/i)).toBeInTheDocument();
    expect(screen.getByText(/Cryptographic Data Integrity Checksum \(SHA-256\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Dr\. Sarah Jenkins, P\.Ag/i)).toBeInTheDocument();
  });

  it('provides active download links for both formal PDF audit certificate and raw CSV archive', async () => {
    render(<SeasonalSustainabilityAuditSection fieldId="field-01" />);

    const pdfLink = screen.getByRole('link', { name: /Download PDF/i });
    expect(pdfLink).toBeInTheDocument();
    expect(pdfLink).toHaveAttribute('href', '/api/v1/fields/field-01/audit/seasonal/pdf');
    expect(pdfLink).toHaveAttribute('download', 'audit_field-01.pdf');

    const csvLink = screen.getByRole('link', { name: /Export CSV/i });
    expect(csvLink).toBeInTheDocument();
    expect(csvLink).toHaveAttribute('href', '/api/v1/fields/field-01/audit/seasonal/csv');
    expect(csvLink).toHaveAttribute('download', 'audit_data_field-01.csv');
  });

  it('toggles the monthly water balance breakdown table on click', async () => {
    render(<SeasonalSustainabilityAuditSection fieldId="field-01" />);

    const toggleBtn = screen.getByRole('button', { name: /View Monthly Water Balance Breakdown/i });
    expect(toggleBtn).toBeInTheDocument();

    // Table not visible initially
    expect(screen.queryByRole('table')).not.toBeInTheDocument();

    // Click to open table
    fireEvent.click(toggleBtn);
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText(/July 2026/i)).toBeInTheDocument();
    expect(screen.getByText(/August 2026/i)).toBeInTheDocument();

    // Click to hide table
    fireEvent.click(screen.getByRole('button', { name: /Hide Monthly Water Balance Breakdown/i }));
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });
});
