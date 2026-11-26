import { render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import App from './App';

test('renders product name and development status', () => {
  render(<App />);

  expect(screen.getByRole('heading', { name: 'Transparent Vote' })).toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent('Приложение находится в разработке');
});
