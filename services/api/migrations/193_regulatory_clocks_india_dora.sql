-- Reporting deadlines for Indian regulators and for DORA.
--
-- 189 fixed the list of regimes in a CHECK. This replaces it with the longer
-- one. tests/test_regulatory_clocks_live.py starts every regime the service
-- knows, so a rule added there and not here fails.
ALTER TABLE case_regulatory_clocks DROP CONSTRAINT IF EXISTS case_regulatory_clocks_regime_check;
ALTER TABLE case_regulatory_clocks ADD CONSTRAINT case_regulatory_clocks_regime_check CHECK (regime IN (
    'cert_in', 'rbi_cyber_incident', 'sebi_cscrf', 'sebi_cscrf_portal',
    'telecom_initial', 'telecom_details', 'telecom_critical', 'dpdp_board',
    'nis2_early_warning', 'nis2_notification', 'nis2_final_report', 'dora_initial',
    'dora_intermediate', 'dora_final', 'gdpr_art33', 'sec_8k_item_105'
));
