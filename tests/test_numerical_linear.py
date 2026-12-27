from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.numerical_linear import study_matrix
from signallab_pc.resources import ResourceLimitError


class NumericalLinearTests(unittest.TestCase):
    def test_matrix_inputs_and_output_dynamic_range(self):
        for operation,options in (('unknown',{}),('solve',{'rhs':[1]}),('diagnostics',{'rhs':[1,2]}),
                                  ('diagnostics',{'rcond':1}),('diagnostics',{'rcond':np.nan})):
            with self.assertRaises(ValueError):
                study_matrix(np.eye(2),operation,**options)
        for scale,target in ((1e-200,1e200),(1e200,1e-200)):
            with self.assertRaises(FloatingPointError):
                study_matrix([[scale]],'solve',rhs=[target])

    def test_complex_factorizations_reconstruct_and_qr_is_unitary(self):
        a = np.array([[0,1j],[2,3],[-1j,4]])
        result = study_matrix(a, 'lu')
        p, l, u = (result.arrays[key] for key in ('P','L','U'))
        assert_allclose(result.scale*(p@l@u), a, rtol=1e-10, atol=1e-12)
        result = study_matrix(a, 'qr')
        q, r = result.arrays['Q'], result.arrays['R']
        assert_allclose(result.scale*(q@r), a, rtol=1e-10, atol=1e-12)
        assert_allclose(q.conj().T@q, np.eye(2), rtol=1e-10, atol=1e-12)
        result = study_matrix(a, 'svd')
        u, s, vh = (result.arrays[key] for key in ('U','s','Vh'))
        assert_allclose(result.scale*((u*s)@vh), a, rtol=1e-10, atol=1e-12)

    def test_hermitian_factor_and_eigenpairs(self):
        a = np.array([[4, 2j], [-2j, 4]])
        result = study_matrix(a,'cholesky')
        factor = result.arrays['L']
        assert_allclose(result.scale*(factor@factor.conj().T),a,rtol=1e-10,atol=1e-12)
        result = study_matrix(a,'eigen')
        values, vectors = result.arrays['eigenvalues'], result.arrays['eigenvectors']
        assert_allclose(np.sort(values.real),[2,6],rtol=1e-10,atol=1e-12)
        assert_allclose(a@vectors,vectors*values,rtol=1e-10,atol=1e-12)
        for invalid in ([[1,1],[0,1]], [[1,1],[1,1]]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                study_matrix(invalid,'cholesky')

    def test_wide_singular_matrix_has_nullspace_and_moore_penrose_inverse(self):
        a = np.array([[1,2j,0], [2,4j,0]])
        result = study_matrix(a,'pseudoinverse')
        inverse = result.arrays['pseudoinverse']
        self.assertEqual(result.rank,1)
        self.assertIsNone(result.condition)
        assert_allclose(a@inverse@a,a,rtol=1e-10,atol=1e-12)
        assert_allclose(inverse@a@inverse,inverse,rtol=1e-10,atol=1e-12)
        for product in (a@inverse,inverse@a):
            assert_allclose(product,product.conj().T,rtol=1e-10,atol=1e-12)
        basis = study_matrix(a,'nullspace').arrays['basis']
        self.assertEqual(basis.shape,(3,2))
        assert_allclose(a@basis,0,atol=1e-12)
        assert_allclose(basis.conj().T@basis,np.eye(2),atol=1e-12)
        solution = study_matrix(a,'solve',rhs=[1,2])
        self.assertEqual(solution.metrics['solution_kind'],'family')
        assert_allclose(solution.arrays['solution'][:,0],[.2,-.4j,0],atol=1e-12)

    def test_least_squares_residual_is_orthogonal_and_incompatibility_is_explicit(self):
        a = np.array([[1,0],[1,1],[1,2]])
        b = np.array([0,0,3])
        with self.assertRaisesRegex(ValueError,'compatible'):
            study_matrix(a,'solve',rhs=b)
        solution = study_matrix(a,'least_squares',rhs=b)
        x = solution.arrays['solution'][:,0]
        assert_allclose(x,[-.5,1.5],atol=1e-12)
        assert_allclose(a.T@(a@x-b),0,atol=1e-12)
        self.assertAlmostEqual(solution.metrics['relative_residual'][0], np.sqrt(1.5)/3)
        self.assertFalse(solution.metrics['compatible'])

    def test_rank_threshold_and_rhs_column_scale_are_independent(self):
        a = np.diag([1,1e-13])
        self.assertEqual(study_matrix(a).rank,2)
        self.assertAlmostEqual(study_matrix(a).condition,1e13)
        self.assertEqual(study_matrix(a,rcond=1e-10).rank,1)
        identity = np.diag([2.,2.])
        target = np.diag([2e300,2e-300])
        result = study_matrix(identity,'solve',rhs=target)
        assert_allclose(result.arrays['solution'],np.diag([1e300,1e-300]),rtol=1e-10,atol=0)

    def test_budget_and_in_flight_cancellation(self):
        with self.assertRaises(ResourceLimitError):
            study_matrix(np.eye(2),context=ExecutionContext(max_work_bytes=1))
        event = Event()
        context = ExecutionContext(cancel=event,progress=lambda value: event.set() if value >= 45 else None)
        with self.assertRaises(OperationCancelled):
            study_matrix(np.eye(2),'svd',context=context)


if __name__ == '__main__':
    unittest.main()
