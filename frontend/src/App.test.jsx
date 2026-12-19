import React from 'react';
import {describe,it,expect} from 'vitest';
import {render,screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import App from './App.jsx';

describe('recruiter application',()=>{
  it('shows a sign-in flow when no session exists',()=>{
    render(<MemoryRouter><App/></MemoryRouter>);
    expect(screen.getByRole('heading',{name:'Welcome back'})).toBeInTheDocument();
    expect(screen.getByRole('button',{name:/sign in/i})).toBeInTheDocument();
  });
});
