import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { api, ApiError } from '../src/api/client';
import { AskReviewerDialog, TranslationCorrectionAction } from '../src/variants/TranslationCorrectionAction';
import { variant } from './variantFixtures';
import { assignment } from './assignmentFixtures';

const document = variant('accepted-corrected', { origin: 'correction', version: 3, translation_status: 'accepted', text_sha256: 'immutable-text-hash' });
const props = { projectKey: 'p', variant: document, username: 'lead', requiredLanguages: ['en', 'de'] };
beforeEach(() => {
  vi.spyOn(api, 'listMembers').mockResolvedValue([{ username: 'reviewer', display_name: 'Bilingual reviewer', pseudonym: 'R', roles: ['annotator'], languages: ['en', 'de'] }]);
  vi.spyOn(api, 'assignTranslationCorrection').mockResolvedValue({ ...assignment, id: 27, task: 'translation_review', project_key: 'p', document_id: document.document_id, username: 'reviewer' });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('requests a repeat review of the exact accepted corrected text only after reviewer and reason are explicit', async () => {
  const genericAssign = vi.spyOn(api, 'createAssignments');
  render(<TranslationCorrectionAction {...props} />);
  expect(api.listMembers).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Ask a reviewer to correct…' }));
  await screen.findByLabelText('Translation reviewer');
  // Issue 613: focusable, aria-disabled, with what is missing.
  expect(screen.getByRole('button', { name: 'Ask the reviewer' }).getAttribute('aria-disabled')).toBe('true');
  expect(screen.getByText('Choose a reviewer and enter a reason.')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Ask the reviewer' }));
  expect(api.assignTranslationCorrection).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Translation reviewer'), { target: { value: 'reviewer' } });
  fireEvent.change(screen.getByLabelText('Reason for another review'), { target: { value: 'Check the source wording again' } });
  fireEvent.click(screen.getByRole('button', { name: 'Ask the reviewer' }));
  await screen.findByText(/Bilingual reviewer.* was asked to correct the translation/);
  expect(api.assignTranslationCorrection).toHaveBeenCalledWith('p', 'accepted-corrected', { username: 'reviewer', expected_text_sha256: 'immutable-text-hash', reason: 'Check the source wording again', confirm_language: false });
  expect(genericAssign).not.toHaveBeenCalled();
});

it('keeps the exact identity and reason after a stale correction request without choosing a newer version', async () => {
  vi.mocked(api.assignTranslationCorrection).mockRejectedValue(new ApiError(409, 'This text has changed', 'REVISION_CONFLICT'));
  const getNewer = vi.spyOn(api, 'getCase');
  render(<TranslationCorrectionAction {...props} />);
  fireEvent.click(screen.getByRole('button', { name: 'Ask a reviewer to correct…' }));
  await screen.findByLabelText('Translation reviewer');
  fireEvent.change(screen.getByLabelText('Translation reviewer'), { target: { value: 'reviewer' } });
  fireEvent.change(screen.getByLabelText('Reason for another review'), { target: { value: 'Preserved reason' } });
  fireEvent.click(screen.getByRole('button', { name: 'Ask the reviewer' }));
  await screen.findByRole('alert');
  expect(screen.getByLabelText('Reason for another review')).toHaveProperty('value', 'Preserved reason');
  expect(api.assignTranslationCorrection).toHaveBeenCalledTimes(1);
  expect(getNewer).not.toHaveBeenCalled();
});

it('requires explicit missing-language confirmation and does not offer native text as a translation correction', async () => {
  vi.mocked(api.listMembers).mockResolvedValue([{ username: 'reviewer', display_name: 'Bilingual reviewer', pseudonym: 'R', roles: ['annotator'], languages: ['de'] }]);
  const view = render(<TranslationCorrectionAction {...props} />);
  fireEvent.click(screen.getByRole('button', { name: 'Ask a reviewer to correct…' }));
  await screen.findByLabelText('Translation reviewer');
  fireEvent.change(screen.getByLabelText('Translation reviewer'), { target: { value: 'reviewer' } });
  fireEvent.change(screen.getByLabelText('Reason for another review'), { target: { value: 'Check source wording' } });
  expect(screen.getByRole('button', { name: 'Ask the reviewer' }).getAttribute('aria-disabled')).toBe('true');
  expect(screen.getByText('Tick the box to assign despite missing en.')).toBeTruthy();
  fireEvent.click(screen.getByRole('checkbox', { name: /missing en/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Ask the reviewer' }));
  await screen.findByText(/was asked to correct the translation/);
  expect(api.assignTranslationCorrection).toHaveBeenCalledWith('p', 'accepted-corrected', expect.objectContaining({ confirm_language: true }));
  view.rerender(<TranslationCorrectionAction {...props} variant={variant('native', { translation_status: null })} />);
  expect(screen.queryByRole('button', { name: 'Ask a reviewer to correct…' })).toBeNull();
});

it('names the step in its heading and reports the request once assigned', async () => {
  render(<TranslationCorrectionAction {...props} defaultOpen />);
  expect(screen.getByRole('heading', { name: 'Ask a reviewer to correct' })).toBeTruthy();
  expect(screen.queryByText('Another translation review')).toBeNull();
  fireEvent.change(await screen.findByLabelText('Translation reviewer'), { target: { value: 'reviewer' } });
  fireEvent.change(screen.getByLabelText('Reason for another review'), { target: { value: 'Check the source wording again' } });
  fireEvent.click(screen.getByRole('button', { name: 'Ask the reviewer' }));
  expect(await screen.findByRole('heading', { name: 'Reviewer asked to correct' })).toBeTruthy();
});

it('explains the refusal while a lead correction of the version is open', async () => {
  vi.mocked(api.assignTranslationCorrection).mockRejectedValue(new ApiError(409, 'exists', 'ASSIGNMENT_EXISTS', { reason: 'lead_correction_open' }));
  render(<TranslationCorrectionAction {...props} defaultOpen />);
  fireEvent.change(await screen.findByLabelText('Translation reviewer'), { target: { value: 'reviewer' } });
  fireEvent.change(screen.getByLabelText('Reason for another review'), { target: { value: 'Dose missing' } });
  fireEvent.click(screen.getByRole('button', { name: 'Ask the reviewer' }));
  expect(await screen.findByText(/^A lead is correcting this version\. Ask a reviewer after that correction is submitted/)).toBeTruthy();
  expect(screen.queryByText(/This task already exists/)).toBeNull();
});

// Issue 613: the dialog from Documents.
it('opens at the reviewer, keeps Ask the reviewer as the primary in the footer and moves focus to Close afterwards', async () => {
  vi.mocked(api.listMembers).mockResolvedValue([
    { username: 'de-only', display_name: 'Annotator', pseudonym: 'ann-0004', roles: ['annotator'], languages: ['de'] },
    { username: 'reviewer', display_name: 'Bilingual reviewer', pseudonym: 'R', roles: ['annotator'], languages: ['en', 'de'] },
  ]);
  render(<AskReviewerDialog {...props} title="Ask a reviewer to correct, case de" onClose={vi.fn()} />);
  const select = await screen.findByLabelText('Translation reviewer');
  await waitFor(() => expect(window.document.activeElement).toBe(select));
  // Readers of both languages first; the other one says what is missing.
  expect([...select.querySelectorAll('option')].map(option => option.textContent)).toEqual(['Choose a reviewer', 'Bilingual reviewer (R)', 'Annotator (ann-0004), does not read en']);
  const footer = window.document.querySelector('.modal-actions') as HTMLElement;
  const ask = within(footer).getByRole('button', { name: 'Ask the reviewer' });
  expect(ask.className).toContain('btn-primary');
  // Issue 660: Cancel first, then the primary, as in every other dialog.
  expect(within(footer).getAllByRole('button').map(button => button.textContent)).toEqual(['Cancel', 'Ask the reviewer']);
  // Issue 556: what is missing is the greyed button's description and tooltip, not a visible line next to it.
  expect(ask.getAttribute('aria-disabled')).toBe('true');
  expect(ask.getAttribute('title')).toBe('Choose a reviewer and enter a reason.');
  const tip = window.document.getElementById(ask.getAttribute('aria-describedby')!)!;
  expect(tip.textContent).toBe('Choose a reviewer and enter a reason.');
  expect(tip.dataset.shown).toBeUndefined();
  expect(footer.querySelector('.dialog-footer-reason')).toBeNull();
  fireEvent.change(select, { target: { value: 'reviewer' } });
  fireEvent.change(screen.getByLabelText('Reason for another review'), { target: { value: 'Check it' } });
  expect(ask.getAttribute('aria-disabled')).toBeNull();
  fireEvent.click(ask);
  await screen.findByText(/was asked to correct the translation/);
  await waitFor(() => expect(window.document.activeElement).toBe(within(footer).getByRole('button', { name: 'Close' })));
});
