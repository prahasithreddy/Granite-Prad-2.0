import { useState } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { Modal, SourceLink } from './ui';

function DialogHarness() {
  const [open, setOpen] = useState(false);
  return <><button onClick={() => setOpen(true)}>Open form</button>{open && <Modal title="Test form" onClose={() => setOpen(false)}><label>Company<input /></label></Modal>}</>;
}

describe('shared accessible components', () => {
  it('labels its dialog, closes on Escape, and restores focus to the trigger', async () => {
    const user = userEvent.setup();
    render(<DialogHarness />);
    const trigger = screen.getByRole('button', { name: 'Open form' });
    await user.click(trigger);
    expect(screen.getByRole('dialog', { name: 'Test form' })).toBeInTheDocument();
    await user.click(screen.getByLabelText('Company'));
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });
  it('never renders an executable source URL', () => {
    render(<SourceLink url="javascript:alert('test')" />);
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
    expect(screen.getByText('No valid source URL')).toBeInTheDocument();
  });
  it('isolates external source links from the opener and describes new tabs', () => {
    render(<SourceLink url="https://source.example.test" />);
    const link = screen.getByRole('link', { name: /View source\s*\(opens in a new tab\)/ });
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    expect(link).toHaveAttribute('target', '_blank');
  });
});