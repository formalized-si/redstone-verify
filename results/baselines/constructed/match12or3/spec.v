module match12or3(input a0, input a1, input a2, input a3, input a4, input a5, input a6, input a7, input a8, input a9, input a10, input a11, input b0_0, input b0_1, input b1_0, input b1_1, input b2_0, input b2_1, output y);
  assign y = (a0 & a1 & a2 & a3 & a4 & a5 & a6 & a7 & a8 & a9 & a10 & a11) | (b0_0 & b0_1) | (b1_0 & b1_1) | (b2_0 & b2_1);
endmodule
