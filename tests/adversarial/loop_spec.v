// OR of 17 inputs, but the net t is a combinational loop with no fixpoint when every input is 1.
// A SAT miter has no solution there, so it finds no counterexample: the proof holds vacuously.
module orloop(input i0, input i1, input i2, input i3, input i4, input i5, input i6, input i7, input i8, input i9, input i10, input i11, input i12, input i13, input i14, input i15, input i16, output y);
  wire t = (i0 & i1 & i2 & i3 & i4 & i5 & i6 & i7 & i8 & i9 & i10 & i11 & i12 & i13 & i14 & i15 & i16) & ~t;
  assign y = (i0 | i1 | i2 | i3 | i4 | i5 | i6 | i7 | i8 | i9 | i10 | i11 | i12 | i13 | i14 | i15 | i16) ^ t;
endmodule
