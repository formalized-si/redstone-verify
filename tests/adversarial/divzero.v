// AND of 24 inputs; on the all-zero input the spec takes 4 % 0, which is x in Verilog.
// Yosys (SAT model and lowering alike) fixes a value there that happens to match the layout.
module modz(input i0, input i1, input i2, input i3, input i4, input i5, input i6, input i7, input i8, input i9, input i10, input i11, input i12, input i13, input i14, input i15, input i16, input i17, input i18, input i19, input i20, input i21, input i22, input i23, output y);
  wire w_all = i0 & i1 & i2 & i3 & i4 & i5 & i6 & i7 & i8 & i9 & i10 & i11 & i12 & i13 & i14 & i15 & i16 & i17 & i18 & i19 & i20 & i21 & i22 & i23;
  wire w_any = i0 | i1 | i2 | i3 | i4 | i5 | i6 | i7 | i8 | i9 | i10 | i11 | i12 | i13 | i14 | i15 | i16 | i17 | i18 | i19 | i20 | i21 | i22 | i23;
  wire [3:0] r = 4'd4 % {3'b000, w_any};
  assign y = w_all | r[0];
endmodule
