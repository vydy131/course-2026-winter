import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { expect, test } from 'vitest';
import App from './App';

test('renders product landing and verification navigation', () => {
  render(<MemoryRouter><App /></MemoryRouter>);

  expect(screen.getByRole('heading', { name: 'Голосование, которое можно проверить' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Проверить квитанцию' })).toBeInTheDocument();
});
