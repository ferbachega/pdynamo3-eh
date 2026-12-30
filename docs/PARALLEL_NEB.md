# Parallel NEB (chain-of-states) calculations

`ChainOfStatesOptimizePath_SystemGeometry` can calculate the energies and gradients of the images of
a path in parallel, with one process per image. It is serial by default. To run in parallel, pass a
process pool factory:

```python
from pBabel      import ExportTrajectory
from pSimulation import ChainOfStatesOptimizePath_SystemGeometry, SGOFProcessPoolFactory

pool = SGOFProcessPoolFactory.WithOptions ( maximumProcesses = 9, poolType = "Multiprocessing" )

# "path.ptGeo" is an existing path, for example from GrowingStringInitialPath.
trajectory = ExportTrajectory ( "path.ptGeo", system, append = True )
report     = ChainOfStatesOptimizePath_SystemGeometry ( system, trajectory          ,
                                                        maximumIterations    = 600  ,
                                                        poolFactory          = pool ,
                                                        rmsGradientTolerance = 0.1  )
print ( report["Converged"], report.get ( "Error" ) )
```

Always check `report`: errors during the iterations are returned in `report["Error"]` and are not raised.

## Pool types

| `poolType`        | Status |
|-------------------|--------|
| `Serial`          | The default. |
| `Multiprocessing` | Recommended. |
| `Futures`         | Does not work at present: the objective function cannot be sent to the processes ("Error getting iterator state"). |
| `MPI2`            | Needs `mpi4py`. Not tested in this fork, and **without** separate scratch directories, so do not use it with DFTB+, ORCA or xtb. |

## How many processes

- With fixed terminal images (the default), N images give N - 2 calculations per iteration. More
  processes than this do not help.
- The images are shared out among the processes, so choose a number that divides N - 2 evenly: for
  11 images, 3 or 9 are better than 4 or 8.
- Processes x threads per process should not exceed the number of cores. Set `OMP_NUM_THREADS`, and
  the thread options of the external program (for example `parallel` in `QCModelXTB`), accordingly.
- Parallel runs are useful when each energy is expensive (QC or QC/MM). For small MM systems there is
  little or no gain.

## External programs: DFTB+, ORCA and xtb

These programs communicate with pDynamo through files. Before this fix (2026-12-30), all the processes of a
pool used the same files, and images were given the energies and gradients of other images **without
any error message**. The `randomJob` and `randomScratch` options did not help, because the random names
were chosen before the processes were created.

**Parallel NEB results obtained with an external program before this fix should be recalculated.**
Serial results, and parallel results with pDynamo's own MM and QC models, are not affected.

Now each process works in its own directory, `process_<pid>_<random>`, inside the scratch directory of
the QC model:

- with `deleteJobFiles = True`, the directories are deleted at the end;
- with `deleteJobFiles = False` (the default of `QCModelXTB`), they are kept, one per process and per
  run, and have to be deleted by hand;
- the directory of a failed calculation is always kept if it has `error_*` files.

If a calculation fails, the message of the original error is now reported, and the other processes are
stopped.

## Tests

Cyclohexane, chair to twist-boat, 11 images, `OMP_NUM_THREADS=1`:

| Test | Result |
|------|--------|
| xtb, image energies of runs with 4 and 9 processes against new serial calculations at the same geometries | largest difference 3e-7 kJ/mol |
| ORCA (HF-3c), one evaluation of 5 images, 3 processes against serial | largest difference 7e-8 kJ/mol |
| QC/MM (xtb and OPLS, water dimer), 4 processes against serial, 3 iterations | largest difference 3e-4 kJ/mol |

DFTB+ uses the same mechanism but has not been tested.

| Full xtb NEB | Iterations | Highest image (kJ/mol) | Time |
|--------------|-----------:|-----------------------:|-----:|
| serial       | 32         | 46.11                  | 5 s  |
| 3 processes  | 31         | 46.11                  | 3 s  |
| 9 processes  | 31         | 46.11                  | 2 s  |

The path of a parallel run is not identical, digit by digit, to that of a serial run: small SCF
differences change the steps of the optimizer. The energies are those of the geometries saved.

`examples/pSimulation/ParallelPathwaysExternalQC.py` repeats the xtb test (it needs xtb).

## The highest image is not a transition state

There is no climbing image. Refine the highest image with a saddle point search, and check that the
result has exactly one imaginary frequency:

```python
BakerSaddleOptimize_SystemGeometry ( system, hessianUpdatingOption = "BOFILL" )
NormalModes_SystemGeometry         ( system )
```

Give `hessianUpdatingOption` explicitly: the default is BFGS, which is not suitable for saddle points.
